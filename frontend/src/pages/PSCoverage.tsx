import { Link } from "react-router-dom";

const panel = "rounded-xl border border-surface-200 bg-white p-5 shadow-sm dark:border-surface-800 dark:bg-surface-900";

const REQUIREMENTS = [
  {
    id: 1,
    requirement: "Collect & process multi-source data",
    coverage: "All 8 sources supported: FIRs, Police Reports, CDRs, Financial Transactions, Criminal History, Surveillance Reports, Social Media Intelligence, and Intelligence Agency Reports — with strict validation, canonical normalization, SHA-256 deduplication, and append-only audit logging.",
    uiLocation: "Case Intake & Structured Evidence",
    uiPath: "/evidence",
    api: "POST /api/v1/cases/{id}/documents, POST /api/v1/cases/{id}/ingestion/csv?kind=cdr|transactions|criminal_history|surveillance|social_media|intelligence",
    demoStep: "Open Structured Evidence, select any of the 6 structured formats (or Case Intake for narrative FIR/Police Reports), and observe validation + graph synchronization.",
  },
  {
    id: 2,
    requirement: "Extract entities (people, locations, vehicles, phones, organizations)",
    coverage: "Hybrid regex + spaCy NER pipeline extracts PERSON, LOCATION, VEHICLE, PHONE, ORG, UPI_ID, BANK_ACCOUNT, AADHAAR, PAN, PASSPORT, SOCIAL_HANDLE, CRIMINAL_RECORD, INTELLIGENCE_REPORT with exact character offsets and victim PII masking.",
    uiLocation: "Case Intake (Extraction Preview)",
    uiPath: "/cases/new",
    api: "POST /api/v1/extraction/preview, POST /api/v1/documents/{id}/process",
    demoStep: "Paste an FIR narrative in Case Intake and click Preview narrative to inspect extracted entities with confidence and exact character offsets.",
  },
  {
    id: 3,
    requirement: "Build relationship maps",
    coverage: "Interactive ForceGraph2D criminal network graph persisted in PostgreSQL + Neo4j, supporting CALLED, TRANSFERRED_TO, OWNS, USED_PHONE, LOCATED_AT, SEEN_AT, FOLLOWS, MENTIONS, PRIOR_OFFENCE_IN, LINKED_BY_INTEL, and cross-case linkage.",
    uiLocation: "Network Analysis & Case Linkage",
    uiPath: "/network?caseId=DEMO-FIR-001",
    api: "GET /api/v1/cases/{id}/graph, GET /api/v1/cases/{id}/linkage",
    demoStep: "Open Network Analysis on DEMO-FIR-001 to see Suresh Sharma connected across all 8 evidence sources in one interactive graph.",
  },
  {
    id: 4,
    requirement: "Identify key influential individuals",
    coverage: "Computes degree, betweenness centrality, PageRank, combined influence score, and greedy-modularity community clusters with plain-language explanations and interactive community colouring.",
    uiLocation: "Network Analysis (Key Players panel)",
    uiPath: "/network?caseId=DEMO-FIR-001",
    api: "GET /api/v1/cases/{id}/influencers, GET /api/v1/cases/{id}/communities",
    demoStep: "Inspect the Key Players side panel, toggle Color by community to view greedy-modularity clusters, and click a Key Player row to highlight & focus the node.",
  },
  {
    id: 5,
    requirement: "Detect suspicious patterns and unusual activities",
    coverage: "Explainable rule-based detectors across CDR (call bursts, unusual hours, frequency spikes, SIM/IMEI switching), Transactions (circular flows, structuring, rapid pass-through, volume spikes), Cross-entity bridges, and Spatio-temporal co-location, plus secondary Isolation Forest outlier scoring and persistent acknowledgement.",
    uiLocation: "Dashboard Anomaly Cards & Network Analysis",
    uiPath: "/dashboard",
    api: "GET /api/v1/dashboard/anomalies, GET /api/v1/cases/{id}/anomalies, POST /api/v1/dashboard/anomalies/{id}/acknowledge",
    demoStep: "On Dashboard, inspect Suspicious pattern & anomaly alerts, click Jump to graph to highlight anomalous nodes/edges, and Acknowledge an alert (verified in Audit Trail).",
  },
  {
    id: 6,
    requirement: "Provide visual and analytical insights to investigators",
    coverage: "Per-suspect Intelligence Brief consolidates linked cases, centrality rank, relationships, active anomalies, source offsets, and shortest-path explanations; Audit Trail verifies SHA-256 hash-chain provenance; PDF evidence export provides courtroom-ready output.",
    uiLocation: "Intelligence Brief & Audit Trail",
    uiPath: "/entities/ent-DEMO-FIR-001-suresh_sharma/brief?caseId=DEMO-FIR-001",
    api: "GET /api/v1/entities/{id}/brief, GET /api/v1/cases/{id}/graph/shortest-path, GET /api/v1/ledger/chain",
    demoStep: "Click Open Intelligence Brief from Suresh Sharma's Entity Dossier to inspect relationships, offsets, shortest paths, and verify provenance in Audit Trail.",
  },
];

export function PSCoverage() {
  return (
    <div className="space-y-6 text-surface-900 dark:text-surface-100">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">SIH26189 Problem Statement Coverage &amp; 5-Minute Walkthrough</h1>
          <p className="mt-1 text-sm text-surface-600 dark:text-surface-300">
            End-to-end mapping of all 6 Problem Statement requirements to live features, API endpoints, and judge demo steps. All inferred leads carry INVESTIGATIVE_LEAD_NOT_FACT.
          </p>
        </div>
        <Link
          to="/network?caseId=DEMO-FIR-001"
          className="rounded-lg bg-primary-600 px-4 py-2 text-xs font-medium text-white hover:bg-primary-700"
        >
          Launch Demo Graph (DEMO-FIR-001)
        </Link>
      </header>

      <div className="space-y-4">
        {REQUIREMENTS.map(item => (
          <section key={item.id} className={panel} aria-label={`Requirement ${item.id}`}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <span className="text-xs font-bold uppercase tracking-wider text-primary-600 dark:text-primary-400">
                  PS Requirement {item.id}
                </span>
                <h2 className="text-lg font-semibold mt-0.5">{item.requirement}</h2>
              </div>
              <Link
                to={item.uiPath}
                className="rounded-lg border border-primary-600 px-3 py-1.5 text-xs font-medium text-primary-700 hover:bg-primary-50 dark:text-primary-300 dark:hover:bg-primary-950/40"
              >
                Open {item.uiLocation} →
              </Link>
            </div>
            <p className="mt-2 text-sm text-surface-700 dark:text-surface-300">{item.coverage}</p>
            <p className="mt-2 text-xs font-mono text-surface-500 dark:text-surface-400">API: {item.api}</p>
            <p className="mt-2 rounded-lg bg-surface-50 p-2.5 text-xs text-surface-700 dark:bg-surface-800/60 dark:text-surface-200">
              <strong>Demo step:</strong> {item.demoStep}
            </p>
          </section>
        ))}
      </div>
    </div>
  );
}
