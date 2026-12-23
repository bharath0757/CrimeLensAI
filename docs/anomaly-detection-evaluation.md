# Anomaly detection evaluation

The version 2 corpus contains 1,000 fictional FIRs, 20,000 call records, and
20,000 transfers. It includes recurring personal contacts, local calling
hours, missed calls, ordinary tower overlap, merchant payments, reimbursements,
and higher-value purchases. It also includes four explicitly labelled groups
of events. Background records are generated independently of those labels.

Run these commands from the repository root in the service test environment.

```bash
node scripts/generate_synthetic_data.mjs
node scripts/validate_synthetic_data.mjs
python scripts/evaluate_anomalies.py
python scripts/evaluate_case_api_anomalies.py
```

## Graph-service results

The same corpus produced **1,653 alerts**, down from **2,758** (40% fewer).
**8 / 1,653 (0.48%)** cited matching planted evidence, up from **7 / 2,758
(0.25%)**. Across the four compatible detector types, **8 / 719 (1.11%)**
matched. All four planted scenarios appeared somewhere in the queue.

| Review depth | Matching alerts | Distinct planted scenarios |
| --- | ---: | ---: |
| First 10 | 1 | 1 / 4 |
| First 20 (default dashboard page) | 2 | 2 / 4 |
| First 50 | 4 | 2 / 4 |
| Entire queue | 8 | 4 / 4 |

| Planted scenario | Compatible detector | Required matching records | Matching alerts | First matching rank |
| --- | --- | ---: | ---: | ---: |
| Circular transfers | `TXN_CIRCULAR_FLOW` | 5 | 1 | 1 |
| Repeated phone co-location | `SPATIOTEMPORAL_COLOCATION` | 4 | 3 | 18 |
| Receiving funnel | `TXN_STRUCTURING` | 3 | 1 | 67 |
| Laundering-chain proxy | `TXN_RAPID_PASSTHROUGH` | 2 | 3 | 68 |

An alert counts only if the detector and minimum number of source records
match. The evaluator uses the full evidence edge set and does not score case
ID overlap alone. The live dashboard first filters by case access and puts
unacknowledged alerts first. Its source data and order can differ from the
fresh offline replay.

The graph ranks source-backed patterns using corroboration across reports,
dated evidence, transfer timing and amount continuity. It requires distinct
dates for repeated co-location and a tight incoming transfer window for
receiving funnels. A ring needs 2-6 chronological transfers in 48 hours,
each at least INR 10,000, with the smallest at least 75% of the largest.
These are heuristic review thresholds. They can miss patterns outside those
bounds. The first two pages still contain many unadjudicated alerts. The
separate five-case bridge fixture returned all three expected identifiers.

## Case API results

The Case API emitted 929 alerts on the same call and transfer records.
**Planted-evidence precision was 1.17% (5 / 429)** across the three detectors
with compatible labels. It returned three pass-through alerts and one
co-location alert that matched planted evidence. Its chronological cycle rule recovered the five-transfer ring. The API has no receiving-funnel rule, so that label
was outside this score. The [detailed Case API output](ANOMALY_VALIDATION.md)
also includes targeted rule tests and the separate legacy CASE dataset.

Both scores measure recovery of the labelled synthetic evidence. Background
alerts were not independently adjudicated, and these results carry no
estimate of precision or guilt in real investigations.
