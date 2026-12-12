"""Load Synthea-generated FHIR bundles into a FHIR server.

Synthea writes one transaction Bundle per patient, plus shared
hospitalInformation*.json and practitionerInformation*.json bundles.
Patient bundles reference those shared resources, so they must load first.

Usage:
    python load_synthea.py path/to/synthea/output/fhir
"""

import json
import sys
import time
from pathlib import Path

import requests

FHIR_BASE = "http://localhost:8080/fhir"
HEADERS = {"Content-Type": "application/fhir+json"}


def post_bundle(path: Path) -> bool:
    bundle = json.loads(path.read_text(encoding="utf-8"))
    resp = requests.post(FHIR_BASE, json=bundle, headers=HEADERS, timeout=300)
    if resp.ok:
        return True
    print(f"  FAILED {path.name}: HTTP {resp.status_code} {resp.text[:300]}")
    return False


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: python load_synthea.py path/to/output/fhir")

    folder = Path(sys.argv[1])
    files = sorted(folder.glob("*.json"))
    if not files:
        sys.exit(f"No .json bundles found in {folder}")

    # Shared bundles first, then one bundle per patient.
    shared = [f for f in files if f.name.startswith(("hospitalInformation", "practitionerInformation"))]
    patients = [f for f in files if f not in shared]

    start = time.time()
    ok = 0
    for i, path in enumerate(shared + patients, start=1):
        print(f"[{i}/{len(files)}] {path.name}")
        ok += post_bundle(path)

    print(f"\nLoaded {ok}/{len(files)} bundles in {time.time() - start:.0f}s")


if __name__ == "__main__":
    main()
