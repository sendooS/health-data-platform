"""Clinical analytics over the FHIR server.

Answers three questions using FHIR REST searches:
  1. Which medications are prescribed most often?
  2. How does the average age of type 2 diabetes patients compare with everyone else?
  3. How has one patient's blood pressure changed over time?

Usage:
    python analytics.py
"""

import time
from collections import Counter
from datetime import date
from statistics import mean

import requests

FHIR_BASE = "http://localhost:8080/fhir"

LOINC = "http://loinc.org"
SNOMED = "http://snomed.info/sct"

BP_PANEL = f"{LOINC}|85354-9"          # Blood pressure panel; holds systolic and diastolic as components
SYSTOLIC = "8480-6"
DIASTOLIC = "8462-4"
TYPE2_DIABETES = f"{SNOMED}|44054006"


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def fetch_all(resource: str, params: dict | None = None, retries: int = 3) -> list[dict]:
    """Return every resource matching a search, following the server's paging links.

    FHIR returns results one page (Bundle) at a time; each page links to the next.
    Server errors (5xx) are retried with a short, increasing backoff.
    """
    url = f"{FHIR_BASE}/{resource}"
    params = {"_count": 200, **(params or {})}
    results = []
    while url:
        for attempt in range(1, retries + 1):
            resp = requests.get(url, params=params, timeout=120)
            if resp.status_code < 500:
                break
            print(f"  server error {resp.status_code} on page, retry {attempt}/{retries}")
            time.sleep(2 * attempt)
        resp.raise_for_status()
        bundle = resp.json()
        results += [e["resource"] for e in bundle.get("entry", [])]
        url = next((l["url"] for l in bundle.get("link", []) if l["relation"] == "next"), None)
        params = None  # the "next" URL already carries the search parameters
    return results


def age_on(birth_date: str, on: date) -> int:
    """Whole years between a FHIR date string ('1985-07-12') and a given date."""
    b = date.fromisoformat(birth_date[:10])
    return on.year - b.year - ((on.month, on.day) < (b.month, b.day))


# --------------------------------------------------------------------------
# 1. Top medications
# --------------------------------------------------------------------------

def drug_name(req: dict, name_by_id: dict) -> str | None:
    """Return a MedicationRequest's drug name.

    medication[x] is a FHIR choice type: the drug is either coded inline
    (medicationCodeableConcept) or referenced as a separate Medication resource
    (medicationReference), whose name is looked up in name_by_id.
    """
    if "medicationCodeableConcept" in req:
        return req["medicationCodeableConcept"]["coding"][0].get("display")
    ref = req.get("medicationReference", {}).get("reference", "")
    return name_by_id.get(ref.removeprefix("Medication/"))


def top_medications(n: int = 10) -> list[tuple[str, int]]:
    """Return the n most prescribed medications as (name, prescription count) pairs."""
    prescriptions = fetch_all(
        "MedicationRequest",
        {"_elements": "medicationCodeableConcept,medicationReference"},
    )
    medications = fetch_all("Medication", {"_elements": "code"})

    # Index Medication resources by id once, so each reference resolves without another request.
    name_by_id = {}
    for m in medications:
        if m.get("code"):
            name_by_id[m["id"]] = m["code"]["coding"][0].get("display")

    names = (drug_name(p, name_by_id) for p in prescriptions)
    return Counter(name for name in names if name).most_common(n)


# --------------------------------------------------------------------------
# 2. Diabetes cohort vs everyone else
# --------------------------------------------------------------------------

def diabetes_cohort_ages() -> tuple[float, float]:
    """Return (average age of living type 2 diabetes patients, average age of all other living patients).

    Deceased patients are excluded: their age "today" isn't meaningful.
    A group with no patients returns NaN rather than a misleading 0.
    """
    conditions = fetch_all("Condition", {"code": TYPE2_DIABETES, "_elements": "subject"})
    patients = fetch_all("Patient", {"_elements": "birthDate,deceasedDateTime"})

    # A patient can have the diagnosis recorded more than once, so collect ids in a set.
    diabetic_ids = set()
    for c in conditions:
        ref = c.get("subject", {}).get("reference")
        if ref:
            diabetic_ids.add(ref.removeprefix("Patient/"))

    today = date.today()
    ages_with_dm, ages_without_dm = [], []

    for p in patients:
        if "deceasedDateTime" in p or "birthDate" not in p:
            continue
        age = age_on(p["birthDate"], today)
        (ages_with_dm if p["id"] in diabetic_ids else ages_without_dm).append(age)

    def avg(ages: list[int]) -> float:
        return mean(ages) if ages else float("nan")

    return avg(ages_with_dm), avg(ages_without_dm)


# --------------------------------------------------------------------------
# 3. Blood pressure history
# --------------------------------------------------------------------------

def get_bp_metrics(components: list) -> tuple[float | None, float | None]:
    """Extract (systolic, diastolic) from a BP panel's components; None if a value is missing."""
    systolic, diastolic = None, None
    for component in components:
        if component.get("code", {}).get("coding"):
            code = component["code"]["coding"][0]["code"]
            if code == SYSTOLIC:
                systolic = component["valueQuantity"]["value"]
            elif code == DIASTOLIC:
                diastolic = component["valueQuantity"]["value"]
    return systolic, diastolic


def bp_history(patient_id: str) -> list[tuple[str, float, float]]:
    """Return (date, systolic, diastolic) for each of a patient's BP readings, oldest first.

    Readings without a date or without both values are skipped.
    """
    observations = fetch_all(
        "Observation",
        {"patient": patient_id, "code": BP_PANEL, "_sort": "date"},
    )

    readings = []
    for o in observations:
        effective = o.get("effectiveDateTime")
        if not effective:
            continue
        systolic, diastolic = get_bp_metrics(o.get("component", []))
        if systolic is None or diastolic is None:
            continue
        readings.append((effective[:10], systolic, diastolic))

    # Sort locally as well, rather than relying on the server's sort order.
    return sorted(readings, key=lambda r: r[0])


def patient_with_most_bp_readings() -> str:
    """Return the id of the patient with the most BP panels on record."""
    panels = fetch_all("Observation", {"code": BP_PANEL, "_elements": "subject"})
    counts = Counter(o["subject"]["reference"].removeprefix("Patient/") for o in panels)
    return counts.most_common(1)[0][0]


# --------------------------------------------------------------------------

def main() -> None:
    print("Top 10 medications")
    for name, count in top_medications(10):
        print(f"  {count:>5}  {name}")

    with_dm, without_dm = diabetes_cohort_ages()
    print(f"\nAverage age, type 2 diabetes: {with_dm:.1f}")
    print(f"Average age, everyone else:  {without_dm:.1f}")

    pid = patient_with_most_bp_readings()
    readings = bp_history(pid)
    print(f"\nBlood pressure for patient {pid} ({len(readings)} readings)")
    for day, sys_bp, dia_bp in readings[-10:]:
        flag = "  HIGH" if sys_bp >= 140 or dia_bp >= 90 else ""
        print(f"  {day}  {sys_bp:>3}/{dia_bp:<3} mmHg{flag}")


if __name__ == "__main__":
    main()
