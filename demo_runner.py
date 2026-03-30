"""Demo helper: fetch the next NEW lead from TwentyCRM and write to data/call_context.json.
Run this before each demo call to load a fresh lead into the agent's context.

Usage:
    python demo_runner.py              # fetch next NEW lead
    python demo_runner.py <person_id>  # fetch a specific lead by ID
"""
import asyncio
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from crm import init_crm, fetch_pending_leads, fetch_lead_by_id

CALL_CONTEXT_PATH = Path(__file__).resolve().parent / "data" / "call_context.json"


def _person_to_context(person: dict) -> dict:
    """Convert a TwentyCRM Person record to our call_context.json format."""
    # TwentyCRM Person fields: id, name (first/last), phone, company, emails, etc.
    # Field names may vary based on TwentyCRM version and custom fields.
    first = person.get("name", {}).get("firstName", "") if isinstance(person.get("name"), dict) else ""
    last = person.get("name", {}).get("lastName", "") if isinstance(person.get("name"), dict) else ""
    full_name = f"{first} {last}".strip() or person.get("firstName", "") + " " + person.get("lastName", "")
    full_name = full_name.strip() or "the contact"

    # Try to get phone from various possible field locations
    phone = person.get("phone", "") or person.get("phones", {})
    if isinstance(phone, dict):
        phone = phone.get("primaryPhoneNumber", "") or ""
    if isinstance(phone, list) and phone:
        phone = phone[0].get("number", "") if isinstance(phone[0], dict) else str(phone[0])

    # Try to get company name
    company = ""
    if person.get("company"):
        comp = person["company"]
        company = comp.get("name", "") if isinstance(comp, dict) else str(comp)

    # Determine inquiry source from custom fields or default to "website"
    source = person.get("inquirySource", "website") or "website"

    return {
        "lead_name": full_name,
        "person_id": person.get("id", ""),
        "lead_company": company,
        "phone_number": str(phone) if phone else "",
        "inquiry_source": source,
        "inquiry_details": person.get("inquiryDetails", "") or "",
        "language_preference": "hi-IN",
    }


async def main():
    """Fetch a lead from CRM and write to call_context.json."""
    ok = await init_crm()
    if not ok:
        print("ERROR: Could not connect to TwentyCRM. Check TWENTY_CRM_URL and TWENTY_CRM_API_KEY in .env")
        sys.exit(1)

    person_id = sys.argv[1] if len(sys.argv) > 1 else None

    if person_id:
        # Fetch specific lead by ID
        person = await fetch_lead_by_id(person_id)
        if not person:
            print(f"ERROR: No lead found with ID: {person_id}")
            sys.exit(1)
        print(f"Fetched lead by ID: {person_id}")
    else:
        # Fetch next NEW lead
        leads = await fetch_pending_leads(limit=1)
        if not leads:
            print("No NEW leads found in CRM. Seed some leads first.")
            sys.exit(1)
        person = leads[0]
        print(f"Fetched next NEW lead: {person.get('id', 'unknown')}")

    # Convert to call context and write to file
    context = _person_to_context(person)

    CALL_CONTEXT_PATH.parent.mkdir(parents=True, exist_ok=True)
    CALL_CONTEXT_PATH.write_text(json.dumps(context, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nCall context written to: {CALL_CONTEXT_PATH}")
    print(f"  Lead:    {context['lead_name']}")
    print(f"  Company: {context['lead_company'] or '(none)'}")
    print(f"  Phone:   {context['phone_number'] or '(none)'}")
    print(f"  Source:  {context['inquiry_source']}")
    print(f"  ID:      {context['person_id']}")
    print(f"\nReady to run: python agent.py dev")


if __name__ == "__main__":
    asyncio.run(main())
