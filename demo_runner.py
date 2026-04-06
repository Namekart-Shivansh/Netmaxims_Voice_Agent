"""Demo helper: fetch the next NEW lead from TwentyCRM and write to data/call_context.json.
Run this before each demo call to load a fresh lead into the agent's context.

Usage:
    python demo_runner.py              # fetch next NEW lead
    python demo_runner.py <person_id>  # fetch a specific lead by ID
    python demo_runner.py --list       # list all NEW leads
"""
import asyncio
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from crm import init_crm, fetch_pending_leads, fetch_lead_by_id

CALL_CONTEXT_PATH = Path(__file__).resolve().parent / "data" / "call_context.json"

# Map TwentyCRM SELECT values to our internal inquiry_source format
_SOURCE_MAP = {
    "WEBSITE": "website",
    "FORM": "form",
    "SOCIAL": "social",
    "REFERRAL": "referral",
    "LINKEDIN": "linkedin",
    "EVENT": "event",
    "CAMPAIGN": "campaign",
    "COLD": "cold",
}


def _person_to_context(person: dict) -> dict:
    """Convert a TwentyCRM Person record to our call_context.json format."""
    # Name: TwentyCRM stores as { firstName, lastName }
    name_obj = person.get("name", {})
    if isinstance(name_obj, dict):
        first = name_obj.get("firstName", "")
        last = name_obj.get("lastName", "")
    else:
        first, last = "", ""
    full_name = f"{first} {last}".strip() or "the contact"

    # Phone: TwentyCRM stores as { primaryPhoneNumber, primaryPhoneCallingCode, ... }
    phones = person.get("phones", {})
    phone = ""
    if isinstance(phones, dict):
        phone = phones.get("primaryPhoneNumber", "") or ""
        calling_code = phones.get("primaryPhoneCallingCode", "")
        if calling_code and phone and not phone.startswith("+"):
            phone = f"{calling_code}{phone}"

    # Company: linked via companyId, depth=1 expands it
    company = ""
    comp = person.get("company")
    if isinstance(comp, dict):
        company = comp.get("name", "")

    # Inquiry source: custom SELECT field, map to our internal format
    raw_source = person.get("inquirySource", "") or ""
    source = _SOURCE_MAP.get(raw_source, raw_source.lower() if raw_source else "website") or "website"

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

    # --list mode: show all NEW leads
    if "--list" in sys.argv:
        leads = await fetch_pending_leads(limit=20)
        if not leads:
            print("No NEW leads found in CRM.")
            return
        print(f"\n{'ID':<40} {'Name':<25} {'Source':<12} {'Phone'}")
        print("-" * 100)
        for p in leads:
            name_obj = p.get("name", {})
            name = f"{name_obj.get('firstName', '')} {name_obj.get('lastName', '')}".strip()
            source = p.get("inquirySource", "")
            phones = p.get("phones", {})
            phone = phones.get("primaryPhoneNumber", "") if isinstance(phones, dict) else ""
            print(f"{p.get('id', '?'):<40} {name:<25} {source:<12} {phone}")
        print(f"\nTotal: {len(leads)} NEW leads")
        return

    person_id = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else None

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
            print("No NEW leads found in CRM. Run: python crm_setup.py --seed")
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
    print(f"  Inquiry: {context['inquiry_details'] or '(none)'}")
    print(f"  ID:      {context['person_id']}")
    print(f"\nReady to run: python agent.py dev")


if __name__ == "__main__":
    asyncio.run(main())
