"""Populate an empty Close account with realistic demo CRM data.

This is developer tooling, not part of the agent. The agent reads Close through
MCP under a read-only scope and can never write; seeding deliberately uses the
Close REST API instead, which is why it lives in its own script.

Usage:
    python seed_close_data.py            # dry run - shows what it would create
    python seed_close_data.py --yes      # actually create the records
    python seed_close_data.py --undo     # delete everything this script created

Every created record id is written to seeded_ids.json so --undo can remove
exactly what was added and nothing else.
"""

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

API = "https://api.close.com/api/v1"
RECORD_FILE = Path(__file__).with_name("seeded_ids.json")

# Company, contact, title, email, phone, lead status, note
LEADS = [
    ("Northwind Logistics", "Dana Whitfield", "VP Operations",
     "dana@northwindlogistics.example", "+15551000101", "Qualified",
     "Inbound from pricing page. Fleet of 120 vehicles, wants route optimisation."),
    ("Bluepeak Analytics", "Marcus Reed", "Head of Data",
     "marcus@bluepeak.example", "+15551000102", "Interested",
     "Met at SaaSConf. Evaluating us against two competitors, decision in Q3."),
    ("Harbor Point Dental", "Priya Nair", "Practice Manager",
     "priya@harborpointdental.example", "+15551000103", "Potential",
     "Cold outreach. Three clinics, currently on spreadsheets."),
    ("Vertex Manufacturing", "Tom Alvarez", "COO",
     "tom@vertexmfg.example", "+15551000104", "Qualified",
     "Referred by Northwind. Needs onboarding for 40 seats."),
    ("Sunder Retail Group", "Aisha Khan", "Director of Sales",
     "aisha@sunderretail.example", "+15551000105", "Customer",
     "Closed last quarter. Expansion conversation started for two more regions."),
    ("Cobalt Health", "Ryan Doyle", "CTO",
     "ryan@cobalthealth.example", "+15551000106", "Not Interested",
     "Went with an in-house build. Revisit in 12 months."),
]

# lead name -> (opportunity status, value in dollars, confidence, note)
OPPORTUNITIES = {
    "Northwind Logistics": ("Proposal Sent", 48000, 60, "Annual plan, 120 seats."),
    "Bluepeak Analytics": ("Demo Completed", 26000, 40, "Demo went well; pricing follow-up needed."),
    "Vertex Manufacturing": ("Contract Sent", 72000, 85, "Contract with legal, expected to sign."),
    "Sunder Retail Group": ("Won", 35000, 100, "Signed annual contract."),
    "Cobalt Health": ("Lost", 30000, 0, "Lost to in-house build."),
}

# lead name -> (task text, days from today)
TASKS = {
    "Northwind Logistics": ("Follow up on the proposal", 1),
    "Bluepeak Analytics": ("Send competitor comparison sheet", 2),
    "Harbor Point Dental": ("Call to qualify budget", -1),  # overdue on purpose
    "Vertex Manufacturing": ("Check contract status with legal", 3),
}


def auth_header(api_key: str) -> dict:
    token = base64.b64encode(f"{api_key}:".encode()).decode()
    return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}


def request(method: str, path: str, headers: dict, payload: dict | None = None):
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=40) as resp:
            raw = resp.read().decode()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()[:200]
        raise RuntimeError(f"{method} {path} failed ({exc.code}): {detail}") from None


def status_map(headers: dict, kind: str) -> dict[str, str]:
    data = request("GET", f"/status/{kind}/", headers)
    return {item["label"]: item["id"] for item in data.get("data", [])}


def load_created() -> dict:
    if RECORD_FILE.exists():
        return json.loads(RECORD_FILE.read_text())
    return {"leads": [], "tasks": []}


def undo(headers: dict) -> int:
    created = load_created()
    lead_ids = created.get("leads", [])
    if not lead_ids:
        print("Nothing recorded in seeded_ids.json - nothing to undo.")
        return 0

    print(f"Deleting {len(lead_ids)} seeded lead(s)...")
    print("Deleting a lead also removes its contacts, opportunities, notes and tasks.\n")
    removed = 0
    for lead_id in lead_ids:
        try:
            request("DELETE", f"/lead/{lead_id}/", headers)
            print(f"  deleted {lead_id}")
            removed += 1
        except RuntimeError as exc:
            print(f"  could not delete {lead_id}: {exc}")

    RECORD_FILE.unlink(missing_ok=True)
    print(f"\nRemoved {removed} lead(s). seeded_ids.json cleared.")
    return 0


def seed(headers: dict, dry_run: bool) -> int:
    lead_statuses = status_map(headers, "lead")
    opp_statuses = status_map(headers, "opportunity")

    missing = [s for _, _, _, _, _, s, _ in LEADS if s not in lead_statuses]
    if missing:
        print(f"These lead statuses do not exist in your org: {sorted(set(missing))}")
        print(f"Available: {sorted(lead_statuses)}")
        return 1

    print(f"{'Would create' if dry_run else 'Creating'}:")
    print(f"  {len(LEADS)} leads (each with one contact, email and phone)")
    print(f"  {len(OPPORTUNITIES)} opportunities across your pipeline")
    print(f"  {len(LEADS)} notes")
    print(f"  {len(TASKS)} tasks (one deliberately overdue)\n")

    if dry_run:
        for name, contact, title, _, _, status, _ in LEADS:
            opp = OPPORTUNITIES.get(name)
            extra = f" | opportunity: {opp[0]} ${opp[1]:,}" if opp else ""
            print(f"  {name:24s} [{status}] contact: {contact}, {title}{extra}")
        print("\nDry run only - nothing was written.")
        print("Re-run with --yes to create these records.")
        return 0

    created = {"leads": [], "tasks": []}
    for name, contact, title, email, phone, status, note in LEADS:
        lead = request("POST", "/lead/", headers, {
            "name": name,
            "status_id": lead_statuses[status],
            "description": note,
            "contacts": [{
                "name": contact,
                "title": title,
                "emails": [{"type": "office", "email": email}],
                "phones": [{"type": "office", "phone": phone}],
            }],
        })
        lead_id = lead["id"]
        created["leads"].append(lead_id)
        print(f"  lead: {name} ({status})")

        request("POST", "/activity/note/", headers, {"lead_id": lead_id, "note": note})

        if name in OPPORTUNITIES:
            opp_status, value, confidence, opp_note = OPPORTUNITIES[name]
            if opp_status in opp_statuses:
                request("POST", "/opportunity/", headers, {
                    "lead_id": lead_id,
                    "status_id": opp_statuses[opp_status],
                    # Close stores monetary values in cents.
                    "value": value * 100,
                    "value_period": "annual",
                    "confidence": confidence,
                    "note": opp_note,
                })
                print(f"        opportunity: {opp_status} ${value:,}")

        if name in TASKS:
            text, offset = TASKS[name]
            task = request("POST", "/task/", headers, {
                "_type": "lead",
                "lead_id": lead_id,
                "text": text,
                "date": (date.today() + timedelta(days=offset)).isoformat(),
            })
            created["tasks"].append(task.get("id"))
            print(f"        task: {text}")

    RECORD_FILE.write_text(json.dumps(created, indent=2))
    print(f"\nDone. Ids recorded in {RECORD_FILE.name}")
    print("Run with --undo to remove everything this script created.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", help="actually create the records")
    parser.add_argument("--undo", action="store_true", help="delete records this script created")
    args = parser.parse_args()

    load_dotenv()
    api_key = os.environ.get("CLOSE_API_KEY", "").strip()
    if not api_key:
        print("Missing CLOSE_API_KEY. Set it in .env and try again.")
        return 1

    headers = auth_header(api_key)
    me = request("GET", "/me/", headers)
    orgs = [o.get("name") for o in me.get("organizations", [])]
    print(f"Close organization: {', '.join(orgs)}\n")

    if args.undo:
        return undo(headers)
    return seed(headers, dry_run=not args.yes)


if __name__ == "__main__":
    sys.exit(main())
