"""TwentyCRM HTTP client for Netmaxims voice agent.

Async (httpx) for non-blocking, low-latency voice agent integration.
All CRM writes happen on disconnect (deferred write pattern) — zero latency during calls.

API reference: TwentyCRM REST API (OpenAPI 3.1)
  - Base URL: TWENTY_CRM_URL/rest/  (e.g. https://crm.namekart.com/rest/)
  - Auth: Bearer token via TWENTY_CRM_API_KEY
  - Filter syntax: field[COMPARATOR]:value  (e.g. leadStage[eq]:"NEW")
  - Pagination: cursor-based (limit, starting_after, ending_before)
  - Response shape: { data: { <objectName>: {...} } } for single, { data: { <pluralName>: [...] } } for list
"""
from __future__ import annotations

from dotenv import load_dotenv

load_dotenv()

import asyncio
import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_client: httpx.AsyncClient | None = None
_lock = asyncio.Lock()


def _get_config() -> tuple[str | None, str | None]:
    """Return (base_url, api_key) from env."""
    return os.environ.get("TWENTY_CRM_URL"), os.environ.get("TWENTY_CRM_API_KEY")


async def _get_client() -> httpx.AsyncClient | None:
    """Return the async HTTP client; create on first use. Thread-safe via lock."""
    global _client
    base_url, api_key = _get_config()
    if not base_url or not api_key:
        return None
    async with _lock:
        if _client is None:
            try:
                # base_url should be like https://crm.namekart.com — we add /rest/ per endpoint
                _client = httpx.AsyncClient(
                    base_url=base_url.rstrip("/"),
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    timeout=httpx.Timeout(10.0),
                )
                logger.info("CRM client initialized for %s", base_url)
            except Exception as e:
                logger.warning("CRM client creation failed: %s", e)
                _client = None
        return _client


async def init_crm() -> bool:
    """Initialize CRM client at startup so first use has no connection latency."""
    client = await _get_client()
    if client is None:
        logger.info("TWENTY_CRM_URL or TWENTY_CRM_API_KEY not set; CRM ops will no-op.")
        return False
    try:
        # Health check: fetch 1 person to verify connection + auth
        resp = await client.get("/rest/people", params={"limit": 1})
        if resp.status_code == 200:
            logger.info("CRM connection verified (status 200)")
            return True
        logger.warning("CRM health check returned %d: %s", resp.status_code, resp.text[:200])
        return False
    except Exception as e:
        logger.warning("CRM health check failed: %s", e)
        return False


# ─── Helper: extract record from TwentyCRM response ───

def _extract_record(resp_json: dict, singular_key: str) -> dict | None:
    """Extract a single record from TwentyCRM response.
    Response shape: { data: { <key>: { ...record } } }
    """
    data = resp_json.get("data")
    if isinstance(data, dict):
        # Try the expected key first (e.g. "person", "createNote")
        record = data.get(singular_key)
        if isinstance(record, dict):
            return record
        # Fallback: return data itself if it has an 'id'
        if "id" in data:
            return data
    return None


def _extract_list(resp_json: dict, plural_key: str) -> list[dict]:
    """Extract a list of records from TwentyCRM response.
    Response shape: { data: { <key>: [ ...records ] } }
    """
    data = resp_json.get("data")
    if isinstance(data, dict):
        records = data.get(plural_key)
        if isinstance(records, list):
            return records
    return []


# ─── Read operations ───

async def fetch_lead_by_id(person_id: str) -> dict | None:
    """Fetch a single lead/person record by ID."""
    if not person_id:
        return None
    client = await _get_client()
    if client is None:
        return None
    try:
        resp = await client.get(f"/rest/people/{person_id}", params={"depth": 1})
        if resp.status_code == 200:
            return _extract_record(resp.json(), "person")
        logger.warning("fetch_lead_by_id %s: status %d", person_id, resp.status_code)
    except Exception as e:
        logger.warning("fetch_lead_by_id failed: %s", e)
    return None


async def fetch_pending_leads(limit: int = 10) -> list[dict]:
    """Fetch leads with leadStage=NEW, ordered by creation date."""
    client = await _get_client()
    if client is None:
        return []
    try:
        resp = await client.get(
            "/rest/people",
            params={
                "filter": 'leadStage[eq]:"NEW"',
                "limit": limit,
                "order_by": "createdAt[AscNullsLast]",
                "depth": 1,
            },
        )
        if resp.status_code == 200:
            return _extract_list(resp.json(), "people")
        logger.warning("fetch_pending_leads: status %d %s", resp.status_code, resp.text[:200])
    except Exception as e:
        logger.warning("fetch_pending_leads failed: %s", e)
    return []


# ─── Write operations (all called on disconnect, never during conversation) ───

async def update_lead_status(
    person_id: str,
    stage: str,
    qualification_data: dict | None = None,
) -> None:
    """Update lead stage and optional qualification fields on a Person record.

    Custom fields on Person (created by crm_setup.py):
        leadStage (SELECT), qualificationScore (NUMBER), callOutcome (TEXT),
        budgetRange (TEXT), timeline (TEXT), interestedService (TEXT), lastCalledAt (DATE_TIME)
    """
    if not person_id:
        logger.debug("update_lead_status: no person_id, skipping")
        return
    client = await _get_client()
    if client is None:
        logger.warning("update_lead_status: no CRM client; skipping")
        return
    payload: dict[str, Any] = {"leadStage": stage}
    if qualification_data:
        payload.update(qualification_data)
    try:
        resp = await client.patch(f"/rest/people/{person_id}", json=payload)
        if resp.status_code in (200, 204):
            logger.info("update_lead_status: %s -> %s (score=%s)", person_id, stage, qualification_data.get("qualificationScore") if qualification_data else "N/A")
        else:
            logger.warning("update_lead_status %s: status %d body=%s", person_id, resp.status_code, resp.text[:300])
    except Exception as e:
        logger.warning("update_lead_status failed: %s", e)
 

async def create_lead_note(
    person_id: str,
    content: str,
    note_type: str = "call_note",
) -> None:
    """Create a note linked to a Person record.

    TwentyCRM Note has bodyV2 (rich text with blocknote + markdown).
    We store plain text in the markdown field for readability.
    Link to Person via a separate noteTarget record.
    """
    content = (content or "").strip()
    if not content or not person_id:
        return 
    client = await _get_client()
    if client is None:
        logger.warning("create_lead_note: no CRM client; skipping")
        return
    try:
        # Step 1: Create the note with bodyV2 (markdown field for plain text content)
        note_resp = await client.post(
            "/rest/notes",
            json={
                "title": f"[{note_type}] AI Voice Agent Call",
                "bodyV2": {
                    "markdown": content,
                },
            },
        )
        if note_resp.status_code in (200, 201):
            note_record = _extract_record(note_resp.json(), "createNote")
            note_id = note_record.get("id") if note_record else None
            if note_id:
                # Step 2: Link note to person via noteTarget
                await client.post(
                    "/rest/noteTargets",
                    json={
                        "noteId": note_id,
                        "personId": person_id,
                    },
                )
            logger.info("create_lead_note: saved for person_id=%s type=%s", person_id, note_type)
        else:
            logger.warning("create_lead_note: status %d body=%s", note_resp.status_code, note_resp.text[:300])
    except Exception as e:
        logger.warning("create_lead_note failed: %s", e)


async def create_opportunity(
    person_id: str,
    title: str,
    stage: str = "NEW",
    details: dict | None = None,
) -> None:
    """Create an Opportunity linked to a Person (for qualified leads).

    TwentyCRM Opportunity stages: NEW, SCREENING, MEETING, PROPOSAL, CUSTOMER
    We use MEETING for leads with booked meetings, NEW for just-qualified.
    """
    if not person_id:
        return
    client = await _get_client()
    if client is None:
        logger.warning("create_opportunity: no CRM client; skipping")
        return
    payload: dict[str, Any] = {
        "name": title,
        "stage": stage,
        "pointOfContactId": person_id,
    }
    if details:
        payload.update(details)
    try:
        resp = await client.post("/rest/opportunities", json=payload)
        if resp.status_code in (200, 201):
            opp_record = _extract_record(resp.json(), "createOpportunity")
            opp_id = opp_record.get("id") if opp_record else "?"
            logger.info("create_opportunity: created id=%s for person_id=%s title=%s", opp_id, person_id, title)
        else:
            logger.warning("create_opportunity: status %d body=%s", resp.status_code, resp.text[:300])
    except Exception as e:
        logger.warning("create_opportunity failed: %s", e)


async def create_followup_task(
    person_id: str,
    title: str,
    due_date: str | None = None,
) -> None:
    """Create a follow-up Task linked to a Person record.

    TwentyCRM Task has: title, bodyV2, dueAt (datetime), status (TODO/IN_PROGRESS/DONE).
    Link to Person via a separate taskTarget record.
    """
    if not person_id:
        return
    client = await _get_client()
    if client is None:
        logger.warning("create_followup_task: no CRM client; skipping")
        return
    payload: dict[str, Any] = {
        "title": title,
        "status": "TODO",
    }
    if due_date:
        # TwentyCRM expects ISO 8601 datetime — append time if only date provided
        if "T" not in due_date:
            due_date = f"{due_date}T10:00:00.000Z"
        payload["dueAt"] = due_date
    try:
        resp = await client.post("/rest/tasks", json=payload)
        if resp.status_code in (200, 201):
            task_record = _extract_record(resp.json(), "createTask")
            task_id = task_record.get("id") if task_record else None
            if task_id:
                # Link task to person via taskTarget
                await client.post(
                    "/rest/taskTargets",
                    json={
                        "taskId": task_id,
                        "personId": person_id,
                    },
                )
            logger.info("create_followup_task: created for person_id=%s title=%s", person_id, title)
        else:
            logger.warning("create_followup_task: status %d body=%s", resp.status_code, resp.text[:300])
    except Exception as e:
        logger.warning("create_followup_task failed: %s", e)


async def mark_lead_disqualified(person_id: str, reason: str) -> None:
    """Mark a lead as DISQUALIFIED and attach a note with the reason."""
    if not person_id:
        return
    await update_lead_status(person_id, "DISQUALIFIED", {"callOutcome": "NOT_QUALIFIED"})
    await create_lead_note(person_id, f"Disqualified: {reason}", note_type="disqualification")
