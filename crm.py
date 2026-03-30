"""TwentyCRM HTTP client. Async (httpx) for non-blocking, low-latency voice agent integration."""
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
        resp = await client.get("/api")
        if resp.status_code < 500:
            logger.info("CRM connection verified (status %d)", resp.status_code)
            return True
        logger.warning("CRM health check returned %d", resp.status_code)
        return False
    except Exception as e:
        logger.warning("CRM health check failed: %s", e)
        return False


async def fetch_lead_by_id(person_id: str) -> dict | None:
    """Fetch a single lead/person record by ID."""
    if not person_id:
        return None
    client = await _get_client()
    if client is None:
        return None
    try:
        resp = await client.get(f"/rest/people/{person_id}")
        if resp.status_code == 200:
            data = resp.json()
            return data.get("data", data)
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
                "filter": '{"leadStage":{"eq":"NEW"}}',
                "limit": str(limit),
                "order_by": "createdAt",
            },
        )
        if resp.status_code == 200:
            data = resp.json()
            records = data.get("data", data) if isinstance(data, dict) else data
            return records if isinstance(records, list) else [records]
        logger.warning("fetch_pending_leads: status %d", resp.status_code)
    except Exception as e:
        logger.warning("fetch_pending_leads failed: %s", e)
    return []


async def update_lead_status(
    person_id: str,
    stage: str,
    qualification_data: dict | None = None,
) -> None:
    """Update lead stage and optional qualification fields on a Person record."""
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
            logger.info("update_lead_status: %s -> %s", person_id, stage)
        else:
            logger.warning("update_lead_status %s: status %d body=%s", person_id, resp.status_code, resp.text[:200])
    except Exception as e:
        logger.warning("update_lead_status failed: %s", e)


async def create_lead_note(
    person_id: str,
    content: str,
    note_type: str = "call_note",
) -> None:
    """Create a note linked to a Person record."""
    content = (content or "").strip()
    if not content or not person_id:
        return
    client = await _get_client()
    if client is None:
        logger.warning("create_lead_note: no CRM client; skipping")
        return
    try:
        # Create the note
        note_resp = await client.post(
            "/rest/notes",
            json={
                "title": f"[{note_type}] AI Voice Agent Call",
                "body": content,
            },
        )
        if note_resp.status_code in (200, 201):
            note_data = note_resp.json()
            note_id = note_data.get("data", note_data).get("id") if isinstance(note_data, dict) else None
            if note_id:
                # Link note to person via noteTarget
                await client.post(
                    "/rest/noteTargets",
                    json={
                        "noteId": note_id,
                        "personId": person_id,
                    },
                )
            logger.info("create_lead_note: saved for person_id=%s type=%s", person_id, note_type)
        else:
            logger.warning("create_lead_note: status %d body=%s", note_resp.status_code, note_resp.text[:200])
    except Exception as e:
        logger.warning("create_lead_note failed: %s", e)


async def create_opportunity(
    person_id: str,
    title: str,
    stage: str = "NEW_LEAD",
    details: dict | None = None,
) -> None:
    """Create an Opportunity linked to a Person (for qualified leads)."""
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
            logger.info("create_opportunity: created for person_id=%s title=%s", person_id, title)
        else:
            logger.warning("create_opportunity: status %d body=%s", resp.status_code, resp.text[:200])
    except Exception as e:
        logger.warning("create_opportunity failed: %s", e)


async def create_followup_task(
    person_id: str,
    title: str,
    due_date: str | None = None,
) -> None:
    """Create a follow-up Task linked to a Person record."""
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
        payload["dueAt"] = due_date
    try:
        resp = await client.post("/rest/tasks", json=payload)
        if resp.status_code in (200, 201):
            task_data = resp.json()
            task_id = task_data.get("data", task_data).get("id") if isinstance(task_data, dict) else None
            if task_id:
                await client.post(
                    "/rest/taskTargets",
                    json={
                        "taskId": task_id,
                        "personId": person_id,
                    },
                )
            logger.info("create_followup_task: created for person_id=%s title=%s", person_id, title)
        else:
            logger.warning("create_followup_task: status %d body=%s", resp.status_code, resp.text[:200])
    except Exception as e:
        logger.warning("create_followup_task failed: %s", e)


async def mark_lead_disqualified(person_id: str, reason: str) -> None:
    """Mark a lead as DISQUALIFIED and attach a note with the reason."""
    if not person_id:
        return
    await update_lead_status(person_id, "DISQUALIFIED", {"callOutcome": "NOT_QUALIFIED"})
    await create_lead_note(person_id, f"Disqualified: {reason}", note_type="disqualification")
