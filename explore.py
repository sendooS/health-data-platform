"""Explore the data on the FHIR server with plain REST calls.

Each function is one FHIR search. Read the URLs as you go: they are the
whole API, and the same URLs work in your browser.

Usage:
    python explore.py
"""

from collections import Counter

import requests

FHIR_BASE = "http://localhost:8080/fhir"


def search(resource: str, params: dict | None = None) -> dict:
    """Run a FHIR search and return the result Bundle."""
    resp = requests.get(f"{FHIR_BASE}/{resource}", params=params, timeout=60)
    resp.raise_for_status()
    return resp.json()


def count(resource: str, params: dict | None = None) -> int:
    """Ask the server for a total instead of the records themselves."""
    params = {**(params or {}), "_summary": "count"}
    return search(resource, params)["total"]


def main() -> None:
    # 1. How much data is there?
    for resource in ["Patient", "Encounter", "Condition", "Observation", "MedicationRequest"]:
        print(f"{resource:<18} {count(resource):>7}")

    # 2. A few patients: name, gender, birth date.
    print("\nFirst 5 patients:")
    bundle = search("Patient", {"_count": 5})
    for entry in bundle.get("entry", []):
        p = entry["resource"]
        name = p["name"][0]
        full = " ".join(name.get("given", []) + [name.get("family", "")])
        print(f"  {p['id']:<38} {full:<28} {p.get('gender', '?'):<7} {p.get('birthDate', '?')}")

    # 3. Search by code: patients diagnosed with type 2 diabetes (SNOMED 44054006).
    diabetes = "http://snomed.info/sct|44054006"
    print(f"\nType 2 diabetes conditions: {count('Condition', {'code': diabetes})}")

    # 4. Most common conditions in the first 200 Condition records.
    bundle = search("Condition", {"_count": 200, "_elements": "code"})
    names = Counter(
        e["resource"]["code"]["coding"][0].get("display", "?")
        for e in bundle.get("entry", [])
        if e["resource"].get("code")
    )
    print("\nTop conditions (sample of 200):")
    for display, n in names.most_common(10):
        print(f"  {n:>4}  {display}")


if __name__ == "__main__":
    main()
