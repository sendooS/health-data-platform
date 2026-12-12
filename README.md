# Health Data Platform

A FHIR R4 server backed by PostgreSQL, loaded with synthetic patient records
and queried through the standard FHIR REST API. Built to learn healthcare
interoperability hands-on, the way real clinical systems exchange data.

```mermaid
flowchart LR
    S[Synthea<br/>synthetic patients] -->|FHIR transaction Bundles| L[load_synthea.py]
    L -->|POST /fhir| H[HAPI FHIR server<br/>R4 REST API]
    H --> P[(PostgreSQL)]
    E[explore.py] -->|FHIR search queries| H
```

## Why FHIR

FHIR (Fast Healthcare Interoperability Resources) is the HL7 standard that
hospitals, EHRs and health apps use to exchange records. Data is modelled as
**resources** (`Patient`, `Encounter`, `Condition`, `Observation`,
`MedicationRequest`) exposed over a REST API, and clinical meaning comes from
**standard code systems** (SNOMED CT for diagnoses, LOINC for lab results)
rather than free text. That is what lets two systems that have never met
understand each other's data.

## What's here

| File | What it does |
|---|---|
| `docker-compose.yml` | Runs HAPI FHIR (R4) with a PostgreSQL database, configured from `.env` |
| `load_synthea.py` | Loads Synthea's transaction Bundles into the server, in dependency order |
| `explore.py` | Counts resources, lists patients, and runs code-based clinical searches |

## Design notes

- **PostgreSQL instead of the default in-memory database**, so data survives
  restarts and the setup is closer to production.
- **Load order matters.** Synthea's patient Bundles reference practitioners and
  organizations through conditional references (by identifier), so the shared
  `hospitalInformation` and `practitionerInformation` Bundles are loaded first.
- **Searches use codes, not text.** For example, type 2 diabetes is queried as
  SNOMED `44054006`, which matches however each system labels the diagnosis.
- **No secrets in the repo.** Database credentials live in a git-ignored `.env`;
  `.env.example` documents the variables.
- **All data is synthetic.** Synthea generates realistic but fictional patients,
  so no real health information is ever involved.

## Run it locally

**Prerequisites:** Docker Desktop, Java 17+ (for Synthea), Python 3.10+ with `requests`.

```bash
# 1. Configure and start the server
cp .env.example .env          # then set your own password
docker compose up -d          # first start takes ~1-2 min
# check: http://localhost:8080/fhir/metadata

# 2. Generate synthetic patients
#    (download synthea-with-dependencies.jar from
#     https://github.com/synthetichealth/synthea/releases)
java -jar synthea-with-dependencies.jar -p 50

# 3. Load and explore
python load_synthea.py output/fhir
python explore.py
```

Example FHIR searches to try in a browser:

- `http://localhost:8080/fhir/Patient?_count=5`
- `http://localhost:8080/fhir/Patient?_summary=count`
- `http://localhost:8080/fhir/Condition?code=http://snomed.info/sct|44054006`
- `http://localhost:8080/fhir/Observation?patient=<patient-id>&_sort=-date`

To stop: `docker compose down` (keeps data) or `docker compose down -v` (deletes it).

## Roadmap

- [x] FHIR R4 server on PostgreSQL with Docker Compose
- [x] Synthetic patient generation and dependency-ordered loading
- [x] Code-based clinical queries over the FHIR REST API
- [ ] Analytics on top of the data (vitals over time, common medications, cohort queries)
- [ ] Cloud deployment with Terraform
- [ ] Security hardening: encryption at rest and in transit, least-privilege IAM,
      audit logging, Canadian data residency (PHIPA-aligned)