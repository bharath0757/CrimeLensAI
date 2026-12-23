# CrimeLensAI - AI-Powered Criminal Network Analysis System

> **Smart India Hackathon 2026** · PS SIH26189 · Ministry of Home Affairs / NCRB Women Safety Division
> Theme: Blockchain & Cybersecurity · Category: Software

[Watch the CrimeLensAI project demo on YouTube](https://youtu.be/E5US4Q6UJoI?si=FBGBtS8QLW5kGzFW)

## Web demo

[CrimeLensAI on Vercel](https://crime-lens-ai-two.vercel.app). See the [free-demo deployment guide](deployment/render/README.md) for the Render and AuraDB setup.

| Role | Email | Public demo password |
| --- | --- | --- |
| Investigator | `investigator@crimelens.ai` | `Investigator123!` |
| Analyst | `analyst@crimelens.ai` | `Analyst123!` |

Use the investigator to create a case, upload a [synthetic FIR fixture](data/demo/firs), process the document, inspect linked cases, and export the evidence report. The analyst can review the assigned demo cases. Use synthetic records only.

Screenshots using synthetic cases from the live demo backend. The linkage view shows shared phone and payment identifiers. Network Analysis shows the selected FIR's extracted entities.

| Non-admin sign-in | Linked cases | Network Analysis |
| --- | --- | --- |
| ![CrimeLensAI sign-in with the investigator and analyst demo accounts](docs/screenshots/demo-login.jpg) | ![Case Linkage showing shared phone and payment evidence](docs/screenshots/demo-linkage.jpg) | ![Investigator network graph showing entities from a synthetic FIR](docs/screenshots/demo-graph.jpg) |

## Why This Exists
Every day, FIRs are filed across thousands of police stations in India - each recorded in isolation. CrimeLensAI breaks this fragmentation by ingesting case data, extracting entities (people, phone numbers, vehicles, UPI IDs, locations) using NLP, linking them across cases in a graph database, and surfacing hidden connections. Every relationship is backed by a tamper-evident, hash-chained audit record traceable to its exact source.

## Architecture

```mermaid
flowchart TD
    UI[Frontend / Web UI] --> API[Case API Gateway]
    
    API --> INGEST[Ingestion Service]
    API --> EXTRACT[Entity Extraction Service]
    API --> GRAPH[Graph Service]
    API --> LEDGER[Audit Ledger Service]
    
    INGEST -.->|Validates| EXTRACT
    EXTRACT --> GRAPH
    EXTRACT -.-> LEDGER
    GRAPH -.-> LEDGER
    
    API --> PG[(PostgreSQL)]
    LEDGER --> PG
    GRAPH --> N4J[(Neo4j)]
```

---

## Real-World Impact

| Before CrimeLensAI | After CrimeLensAI |
|---|---|
| Five missing-person FIRs filed in five districts — each treated as an isolated case | System flags that all five share a common phone number and vehicle registration — investigator sees a trafficking network, not five unrelated cases |
| When an SHO transfers, years of pattern knowledge walk out the door | Institutional memory lives in the graph — the next officer inherits every connection ever surfaced |
| Cross-district coordination requires manual phone calls and months of paperwork | Shared dashboard shows linked cases across jurisdictions in real time |
| "We found the connection" is an oral claim — inadmissible, untraceable | Every link is backed by a hash-chained audit record with source offsets — verifiable, tamper-evident, courtroom-ready |
| Financial trails across UPI IDs require forensic accountants and weeks of effort | Automated entity extraction flags shared UPI IDs across cases instantly |

---

## Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend** | React 18, TypeScript, Tailwind CSS, Vite | Investigator-facing web UI |
| **Graph Visualization** | Cytoscape.js / react-force-graph | Interactive case-linkage network |
| **API Gateway** | Python, FastAPI | Orchestration & case management |
| **NLP / Extraction** | Python, spaCy, FastAPI | Entity extraction & resolution |
| **Graph Database** | Neo4j, Python, FastAPI | Cross-case linkage & network analysis |
| **Audit Ledger** | Python, FastAPI, hashlib | Hash-chain tamper-evidence & RBAC |
| **Relational DB** | PostgreSQL | Case, entity, and user storage |
| **Containerization** | Docker, Docker Compose | Local dev & independent deployment |
| **Shared Types** | TypeScript + Python (Pydantic) | Cross-module API contract sync |

---

## Module Ownership

> **IMPORTANT:** While specific members act as Leads for various modules, **ALL collaborators are eligible to write, access, and change code anywhere in this repository.**

| Folder | Lead | Responsibility |
|---|---|---|
| `/services/audit-ledger-service/` | **Member 1 (@reshmasri009)** | Hash-chain ledger, JWT auth, RBAC, privacy masking |
| `/services/case-api/`<br>`/services/ingestion-service/` | **Member 2 (@reshmasri009)** | Orchestration API, ingestion validation, PostgreSQL |
| `/services/entity-extraction-service/` | **Member 3 (@bharath0757)** | NLP entity extraction, fuzzy matching & resolution |
| `/services/graph-service/` | **Member 4 (@jithendar-guttula)** | Neo4j graph operations, cross-case linkage, analytics |
| `/frontend/` | **Member 5 (@avskrishna2-coder)** | React frontend - Case Intake, Dashboard, Audit Trail |

*Note: See `docs/team-ownership/OWNERSHIP.md` for complete details.*

---

## Local Setup

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) & [Docker Compose](https://docs.docker.com/compose/install/) v2+
- [Node.js](https://nodejs.org/) 24 & npm (for frontend development)
- [Python](https://www.python.org/) 3.11+ (for backend development)
- Git

### One-Command Start

```bash
# Clone the repository
git clone https://github.com/bharath0757/CrimeLensAI.git
cd CrimeLensAI

# Create the local secret file and fill every blank value
cp .env.example .env

# Start all services + databases
docker compose up -d --build --wait
```

The default Compose profile exposes only the investigator UI and Case API. All
databases and internal services remain isolated on the Docker network:

| Service | URL |
|---|---|
| Web Frontend | http://localhost:5173 |
| Case API Gateway | http://localhost:8000/docs |
| Health and dependency status | http://localhost:8000/health |

The first administrator is created from `BOOTSTRAP_ADMIN_EMAIL` and
`BOOTSTRAP_ADMIN_PASSWORD`. Synthetic data is disabled by default. For a judge
demo, set both `SEED_SYNTHETIC=true`, `ALLOW_DEMO_SEED=true`, and
`VITE_ENABLE_DEMO_ACCOUNTS=true`; this loads the deterministic 1,000-FIR,
20,000-CDR, 20,000-transaction corpus plus criminal history, surveillance, social
media intelligence, intelligence reports, and the `DEMO-FIR-001..005` showcase.

Ready-to-upload presentation FIRs and the recommended judge-demo sequence are
available in [`docs/presentation/JUDGE_DEMO_BRIEF.md`](docs/presentation/JUDGE_DEMO_BRIEF.md)
and [`docs/PS_COVERAGE.md`](docs/PS_COVERAGE.md).

### Capabilities Across All 6 SIH26189 Requirements

1. **Multi-source data ingestion (8 sources):** FIRs, Police Reports, CDRs, Financial Transactions, Criminal History records, Surveillance reports, Social Media intelligence, and Intelligence Agency reports with strict validation, canonical normalization, SHA-256 deduplication, and append-only audit logging.
2. **Entity extraction & resolution:** Hybrid regex + spaCy NER (`PERSON`, `LOCATION`, `VEHICLE`, `PHONE`, `ORG`, `UPI_ID`, `BANK_ACCOUNT`, `AADHAAR`, `PAN`, `PASSPORT`, `SOCIAL_HANDLE`, `CRIMINAL_RECORD`, `INTELLIGENCE_REPORT`) with exact source offsets and victim PII masking.
3. **Interactive relationship maps:** PostgreSQL + Neo4j + ForceGraph2D visualization across all entity and relationship types (`CALLED`, `TRANSFERRED_TO`, `OWNS`, `USED_PHONE`, `LOCATED_AT`, `SEEN_AT`, `FOLLOWS`, `MENTIONS`, `PRIOR_OFFENCE_IN`, `LINKED_BY_INTEL`, `OPERATES_HANDLE`, `REPORTED_BY`).
4. **Key influencer ranking & communities:** Combined centrality ranking (`degree`, `betweenness`, `PageRank`, `combined_score`), greedy modularity community detection with toggleable cluster colouring, and plain-language explanations (`GET /api/v1/cases/{id}/influencers`).
5. **Explainable anomaly detection:** Rule-based detectors across CDR (bursts, unusual hours, frequency spikes, SIM/IMEI switching), Transactions (circular flows, structuring, rapid pass-through, volume spikes), Cross-entity bridges, and Spatio-temporal co-location, paired with a secondary deterministic Isolation Forest outlier score and persistent acknowledgement (`docs/anomaly-detection-evaluation.md`).
6. **Investigator explainability:** Per-suspect **Intelligence Brief** (`/entities/{id}/brief`), **PS Coverage** walkthrough page (`/ps-coverage`), SHA-256 **Audit Trail** (`/audit`), and courtroom-ready A4 PDF evidence reports.

### Demo Walkthrough & Seed-Data Reset

```bash
# Run the automated 6-requirement demo walkthrough against a live stack
python scripts/demo_walkthrough.py --api-url http://127.0.0.1:8000

# Reset and re-seed demo data cleanly in Docker Compose
python scripts/reset_demo_data.py
```

### Known Limitations & Unverified Scope

- **Regional-language NLP:** Current extraction uses English spaCy (`en_core_web_sm`) plus regex rules; Hindi/regional-language FIRs are unverified.
- **OCR on scanned documents:** The Case API container bundles Tesseract and models for printed English, Hindi, and Telugu. Image and scanned-PDF extraction follows the page and file limits in Case Intake.
- **Large-scale production benchmarks:** Validation was run on the deterministic 1,000-FIR / 20,000-CDR / 20,000-TXN synthetic corpus (`docs/anomaly-detection-evaluation.md`), not on multi-million-row real police production workloads.

### Deployment

- [Free demo on Vercel, Render, and AuraDB](deployment/render/README.md).
- [Proposed AWS architecture and staging deployment](deployment/aws/README.md#proposed-aws-architecture).
- [FIR evaluation protocol](docs/development/fir-evaluation.md).

### Developing a single service

Each service can also run standalone:

```bash
# Example: Run extraction service locally
cd services/entity-extraction-service
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001
```

```bash
# Example: Run frontend locally
cd frontend
npm install
npm run dev
```

---

## Git Workflow

### Branch Naming

```
feature/<module>/<short-description>
```

**Examples:**
- `feature/extraction/fuzzy-matching`
- `feature/graph/community-detection`
- `feature/ledger/hash-chain`
- `feature/api/case-crud`
- `feature/web/case-intake-ui`

### Shared Ownership & Contracts

Although we have Leads for different modules, **the repository is open to all collaborators**. You can fix bugs or add features in any folder. 

However, **shared contracts** live in `/contracts/`. Changes here require team-wide consensus because they affect everyone's interfaces.

### API Contract First

Before coding, ensure the OpenAPI spec in `/contracts/openapi/` is updated. This locks the contract so:
- The frontend can build against stable response shapes
- Other services can integrate without waiting on implementation

### PR Flow

1. Branch off `develop` 
2. Work on your feature
3. Open PR into `develop`
4. Anyone from the team can review and approve it!
5. `main` is reserved for **stable, demo-ready** state only.

GitHub Actions validates TypeScript, frontend tests, all Python service tests,
Python lint, deterministic datasets, Docker startup, real FIR extraction,
structured evidence ingestion, PostgreSQL/Neo4j writes, and audit verification.

---

## Future Scope

These are not aspirational features — they are a realistic institutional rollout path:

### Phase 2: CCTNS / NATGRID Integration
- Ingest live CCTNS case feeds via a standardized adapter
- Publish verified linkages back to NATGRID's intelligence layer
- Compliance with MHA data-sharing protocols and MeitY security standards

### Phase 3: Predictive Risk Scoring
- Train supervised models on historically linked cases to score new FIRs for linkage probability at intake
- Alert investigators proactively: "This new FIR shares 3 entities with a known trafficking cluster"

### Phase 4: Multilingual NER
- Extend spaCy pipelines to Hindi, Tamil, Telugu, Bengali, and Marathi FIR text

---

<p align="center">
  <strong>CrimeLensAI</strong> — Built for investigators, not dashboards.
</p>
