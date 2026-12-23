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

**Planted-evidence precision was 0.25% across all alerts (7 / 2,758)** and
**0.38% among the four detectors with a corresponding planted label
(7 / 1,824)**. Three of the four planted scenarios yielded a matching alert.

An alert must come from the detector named below and cite the minimum number
of matching planted CDR or transaction records. The evaluation reads each
alert's full edge set because the displayed list of evidence references is
capped. Sharing a case ID alone earns no match. The detector code and
thresholds are unchanged.

| Label | Compatible graph detector | Required planted records | Matching alerts |
| --- | --- | ---: | ---: |
| Laundering-chain proxy | `TXN_RAPID_PASSTHROUGH` | 2 | 3 |
| Receiving funnel | `TXN_STRUCTURING` | 3 | 1 |
| Circular transfers | `TXN_CIRCULAR_FLOW` | 5 | 0 |
| Repeated phone co-location | `SPATIOTEMPORAL_COLOCATION` | 4 | 3 |

| Graph detector | Alerts | Matched | Unmatched | Planted-evidence precision |
| --- | ---: | ---: | ---: | ---: |
| `TXN_RAPID_PASSTHROUGH` | 46 | 3 | 43 | 6.52% |
| `TXN_STRUCTURING` | 245 | 1 | 244 | 0.41% |
| `TXN_CIRCULAR_FLOW` | 1 | 0 | 1 | 0.00% |
| `SPATIOTEMPORAL_COLOCATION` | 1,532 | 3 | 1,529 | 0.20% |
| Detectors without a planted label | 934 | 0 | 934 | — |

The graph detector reports one representative ring per connected component.
The ring it reported did not contain all five planted transfers. The separate
five-case bridge fixture returned all three expected shared identifiers.

## Case API results

The Case API emitted 929 alerts on the same call and transfer records.
**Planted-evidence precision was 0.93% (4 / 429)** across the three detectors
with compatible labels. It returned three pass-through alerts and one
co-location alert that matched planted evidence. Its chronological cycle rule
missed the planted ring. The API has no receiving-funnel rule, so that label
was outside this score. The [detailed Case API output](ANOMALY_VALIDATION.md)
also includes targeted rule tests and the separate legacy CASE dataset.

Both scores measure recovery of the labelled synthetic evidence. Background
alerts were not independently adjudicated, and these results carry no
estimate of precision or guilt in real investigations.
