"""One-time setup: create custom fields on TwentyCRM Person object for lead qualification.

Run once before first demo:
    python crm_setup.py

Creates these custom fields on People (does NOT modify existing fields/data):
- leadStage (SELECT): NEW, CONTACTED, MEETING_BOOKED, DISQUALIFIED
- qualificationScore (NUMBER): 0-100 CHAMP score
- callOutcome (TEXT): last call result
- budgetRange (TEXT): disclosed budget
- timeline (TEXT): when to start
- interestedService (TEXT): app_type from discovery
- inquirySource (SELECT): website, form, social, referral, linkedin, event, campaign, cold
- lastCalledAt (DATE_TIME): timestamp of last call

Also seeds demo leads if --seed flag is passed (existing data is NOT touched):
    python crm_setup.py --seed
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from typing import Optional

import httpx
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

BASE_URL = os.environ.get("TWENTY_CRM_URL", "").rstrip("/")
API_KEY = os.environ.get("TWENTY_CRM_API_KEY", "")


def _headers():
    return {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }


# ─── Custom fields to ADD on the Person object ───
# Only adds new fields — skips any that already exist by name.

CUSTOM_FIELDS = [
    {
        "name": "leadStage",
        "label": "Lead Stage",
        "type": "SELECT",
        "description": "Current stage of the lead in qualification pipeline",
        "icon": "IconProgress",
        "options": [
            # Simplified: 4 stages only
            # NEW = haven't called yet
            # CONTACTED = called, warm lead, callback scheduled
            # MEETING_BOOKED = qualified + meeting scheduled (this IS qualified)
            # DISQUALIFIED = not interested, no need, wrong number
            {"label": "New", "value": "NEW", "color": "sky", "position": 0},
            {"label": "Contacted", "value": "CONTACTED", "color": "blue", "position": 1},
            {"label": "Meeting Booked", "value": "MEETING_BOOKED", "color": "green", "position": 2},
            {"label": "Disqualified", "value": "DISQUALIFIED", "color": "red", "position": 3},
        ],
    },
    {
        "name": "qualificationScore",
        "label": "Qualification Score",
        "type": "NUMBER",
        "description": "CHAMP score 0-100 from AI voice agent",
        "icon": "IconStar",
    },
    {
        "name": "callOutcome",
        "label": "Call Outcome",
        "type": "TEXT",
        "description": "Result of the last qualification call",
        "icon": "IconPhone",
    },
    {
        "name": "budgetRange",
        "label": "Budget Range",
        "type": "TEXT",
        "description": "Disclosed budget range from qualification call",
        "icon": "IconCurrencyRupee",
    },
    {
        "name": "timeline",
        "label": "Timeline",
        "type": "TEXT",
        "description": "When they want to start the project",
        "icon": "IconCalendar",
    },
    {
        "name": "interestedService",
        "label": "Interested Service",
        "type": "TEXT",
        "description": "Type of service the lead is interested in",
        "icon": "IconBriefcase",
    },
    {
        "name": "inquiryDetails",
        "label": "Inquiry Details",
        "type": "TEXT",
        "description": "Short message or query from the lead form submission",
        "icon": "IconMessage",
    },
    {
        "name": "inquirySource",
        "label": "Inquiry Source",
        "type": "SELECT",
        "description": "How the lead found Netmaxims",
        "icon": "IconRoute",
        "options": [
            {"label": "Website", "value": "WEBSITE", "color": "blue", "position": 0},
            {"label": "Form", "value": "FORM", "color": "sky", "position": 1},
            {"label": "Social Media", "value": "SOCIAL", "color": "purple", "position": 2},
            {"label": "Referral", "value": "REFERRAL", "color": "green", "position": 3},
            {"label": "LinkedIn", "value": "LINKEDIN", "color": "blue", "position": 4},
            {"label": "Event", "value": "EVENT", "color": "orange", "position": 5},
            {"label": "Campaign", "value": "CAMPAIGN", "color": "yellow", "position": 6},
            {"label": "Cold", "value": "COLD", "color": "gray", "position": 7},
        ],
    },
    {
        "name": "lastCalledAt",
        "label": "Last Called At",
        "type": "DATE_TIME",
        "description": "Timestamp of last AI voice agent call",
        "icon": "IconClock",
    },
]


# ─── Demo leads to seed (Indian names, Netmaxims context) ───
# Existing people (Brian Chesky, Dario Amodei etc.) are NOT touched.

DEMO_LEADS = [
    {
        "name": {"firstName": "Rajesh", "lastName": "Sharma"},
        "phones": {"primaryPhoneNumber": "9876543210", "primaryPhoneCountryCode": "IN", "primaryPhoneCallingCode": "+91"},
        "emails": {"primaryEmail": "rajesh.sharma@techsolutions.in"},
        "city": "Delhi",
        "jobTitle": "CTO",
        "leadStage": "NEW",
        "inquirySource": "WEBSITE",
    },
    {
        "name": {"firstName": "Priya", "lastName": "Patel"},
        "phones": {"primaryPhoneNumber": "9823456789", "primaryPhoneCountryCode": "IN", "primaryPhoneCallingCode": "+91"},
        "emails": {"primaryEmail": "priya@fashionboutique.com"},
        "city": "Mumbai",
        "jobTitle": "Founder",
        "leadStage": "NEW",
        "inquirySource": "SOCIAL",
    },
    {
        "name": {"firstName": "Amit", "lastName": "Verma"},
        "phones": {"primaryPhoneNumber": "9812345678", "primaryPhoneCountryCode": "IN", "primaryPhoneCallingCode": "+91"},
        "emails": {"primaryEmail": "amit.v@logisticsplus.in"},
        "city": "Faridabad",
        "jobTitle": "Operations Manager",
        "leadStage": "NEW",
        "inquirySource": "REFERRAL",
    },
    {
        "name": {"firstName": "Neha", "lastName": "Gupta"},
        "phones": {"primaryPhoneNumber": "9898765432", "primaryPhoneCountryCode": "IN", "primaryPhoneCallingCode": "+91"},
        "emails": {"primaryEmail": "neha@edutechstart.com"},
        "city": "Noida",
        "jobTitle": "CEO",
        "leadStage": "NEW",
        "inquirySource": "LINKEDIN",
    },
    {
        "name": {"firstName": "Vikram", "lastName": "Singh"},
        "phones": {"primaryPhoneNumber": "9765432109", "primaryPhoneCountryCode": "IN", "primaryPhoneCallingCode": "+91"},
        "emails": {"primaryEmail": "vikram@healthcarechain.in"},
        "city": "Gurgaon",
        "jobTitle": "Director",
        "leadStage": "NEW",
        "inquirySource": "FORM",
    },
    {
        "name": {"firstName": "Sagar", "lastName": "Desai"},
        "phones": {"primaryPhoneNumber": "9654321098", "primaryPhoneCountryCode": "IN", "primaryPhoneCallingCode": "+91"},
        "emails": {"primaryEmail": "sagar@randomcorp.com"},
        "city": "Pune",
        "jobTitle": "",
        "leadStage": "NEW",
        "inquirySource": "CAMPAIGN",
    },
]


async def find_person_object_id(client: httpx.AsyncClient) -> str | None:
    """Find the objectMetadataId for the Person object."""
    # TwentyCRM metadata API path: /rest/metadata/objects
    resp = await client.get(f"{BASE_URL}/rest/metadata/objects", headers=_headers())
    if resp.status_code != 200:
        logger.error("Failed to list objects: %d %s", resp.status_code, resp.text[:300])
        return None
    data = resp.json()
    objects = data.get("data", {}).get("objects", [])
    for obj in objects:
        if obj.get("nameSingular") == "person":
            logger.info("Found Person object: id=%s", obj["id"])
            return obj["id"]
    logger.error("Person object not found. Available: %s", [o.get("nameSingular") for o in objects])
    return None


async def get_existing_field_names(client: httpx.AsyncClient, object_id: str) -> set[str]:
    """Get names of all existing fields on the Person object (standard + custom)."""
    # Single-object endpoint returns fields embedded — no filter issues
    resp = await client.get(f"{BASE_URL}/rest/metadata/objects/{object_id}", headers=_headers())
    if resp.status_code != 200:
        logger.warning("Failed to get object fields: %d", resp.status_code)
        return set()
    data = resp.json()
    fields = data.get("data", {}).get("object", {}).get("fields", [])
    custom = [f for f in fields if f.get("isCustom")]
    standard = [f for f in fields if not f.get("isCustom")]
    logger.info("Person has %d fields (%d standard, %d custom)", len(fields), len(standard), len(custom))
    if custom:
        for f in custom:
            logger.info("  Existing custom: %s (%s)", f["name"], f["type"])
    return {f.get("name") for f in fields}


async def create_custom_fields(client: httpx.AsyncClient, object_id: str):
    """Create custom fields on Person object. Skips any that already exist."""
    existing = await get_existing_field_names(client, object_id)

    created = 0
    skipped = 0
    for field_def in CUSTOM_FIELDS:
        if field_def["name"] in existing:
            logger.info("  SKIP %s (already exists)", field_def["name"])
            skipped += 1
            continue

        payload = {
            "name": field_def["name"],
            "label": field_def["label"],
            "type": field_def["type"],
            "description": field_def.get("description", ""),
            "icon": field_def.get("icon", "IconNote"),
            "objectMetadataId": object_id,
            "isNullable": True,
        }
        if "options" in field_def:
            payload["options"] = field_def["options"]

        resp = await client.post(f"{BASE_URL}/rest/metadata/fields", headers=_headers(), json=payload)
        if resp.status_code in (200, 201):
            logger.info("  CREATED %s (%s)", field_def["name"], field_def["type"])
            created += 1
        else:
            logger.error("  FAILED %s: %d %s", field_def["name"], resp.status_code, resp.text[:300])

    logger.info("Done: %d created, %d skipped", created, skipped)


async def seed_demo_leads(client: httpx.AsyncClient):
    """Add demo leads. Checks by email to avoid duplicates. Does NOT modify existing people."""
    # Get existing emails to avoid duplicates
    resp = await client.get(f"{BASE_URL}/rest/people", headers=_headers(), params={"limit": 60})
    existing_emails = set()
    if resp.status_code == 200:
        data = resp.json()
        people = data.get("data", {}).get("people", [])
        for p in people:
            emails = p.get("emails", {})
            if isinstance(emails, dict):
                primary = emails.get("primaryEmail", "")
                if primary:
                    existing_emails.add(primary.lower())

    created = 0
    skipped = 0
    for lead in DEMO_LEADS:
        email = lead.get("emails", {}).get("primaryEmail", "").lower()
        if email in existing_emails:
            logger.info("  SKIP %s %s (email exists)", lead["name"]["firstName"], lead["name"]["lastName"])
            skipped += 1
            continue

        resp = await client.post(f"{BASE_URL}/rest/people", headers=_headers(), json=lead)
        if resp.status_code in (200, 201):
            resp_data = resp.json()
            # Response shape: { data: { createPerson: { id: ... } } }
            pid = resp_data.get("data", {}).get("createPerson", {}).get("id", "?")
            logger.info("  CREATED %s %s (id=%s)", lead["name"]["firstName"], lead["name"]["lastName"], pid)
            created += 1
        else:
            logger.error("  FAILED %s: %d %s", lead["name"]["firstName"], resp.status_code, resp.text[:300])

    logger.info("Demo leads: %d created, %d skipped", created, skipped)


async def main():
    if not BASE_URL or not API_KEY:
        print("ERROR: Set TWENTY_CRM_URL and TWENTY_CRM_API_KEY in .env")
        print("  TWENTY_CRM_URL=https://crm.namekart.com")
        print("  TWENTY_CRM_API_KEY=<your-api-key>")
        sys.exit(1)

    print(f"TwentyCRM: {BASE_URL}")
    print()

    async with httpx.AsyncClient(timeout=30.0) as client:
        # Step 1: Find Person object metadata ID
        print("Step 1: Finding Person object...")
        object_id = await find_person_object_id(client)
        if not object_id:
            sys.exit(1)

        # Step 2: Create custom fields (skips existing ones)
        print("\nStep 2: Adding custom fields (existing fields/data untouched)...")
        await create_custom_fields(client, object_id)

        # Step 3: Seed demo leads (if --seed)
        if "--seed" in sys.argv:
            print("\nStep 3: Seeding demo leads (existing people untouched)...")
            await seed_demo_leads(client)
        else:
            print("\nSkipping lead seeding (use --seed to create demo leads)")

    print("\nDone! Next steps:")
    print("  python demo_runner.py       # fetch next lead")
    print("  python agent.py dev         # start voice agent")


if __name__ == "__main__":
    asyncio.run(main())
