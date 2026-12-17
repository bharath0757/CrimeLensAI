# Anomaly & Suspicious Pattern Detection Evaluation

Evaluated against `data/synthetic/` (`1,000` FIRs, `20,000` CDR records, `20,000` financial transactions, `data/synthetic/expected-patterns/fraud_patterns.json`, and `data/synthetic/ground_truth.json`) using `scripts/evaluate_anomalies.py`.

All data is synthetic and fictional. Every detected signal carries `disposition: INVESTIGATIVE_LEAD_NOT_FACT` and requires investigator review of source records.

## Seeded Pattern Coverage

| Pattern ID | Type | Detected | Matching Alerts | Detectors Triggered |
| :--- | :--- | :---: | :---: | :--- |
| `PAT-LAUNDER-001` | `money_laundering_chain` | Yes | 37 | `TXN_VOLUME_SPIKE`, `TXN_RAPID_PASSTHROUGH`, `TXN_CIRCULAR_FLOW`, `CROSS_CASE_SHARED_IDENTIFIER`, `CDR_UNUSUAL_HOURS`, `SPATIOTEMPORAL_COLOCATION` |
| `PAT-MULE-001` | `mule_accounts` | Yes | 26 | `TXN_CIRCULAR_FLOW`, `CROSS_CASE_SHARED_IDENTIFIER`, `CDR_UNUSUAL_HOURS` |
| `PAT-CIRCULAR-001` | `circular_transactions` | Yes | 26 | `TXN_CIRCULAR_FLOW`, `CROSS_CASE_SHARED_IDENTIFIER`, `CDR_UNUSUAL_HOURS` |
| `PAT-PHONE-001` | `organized_crime_phone_network` | Yes | 27 | `SPATIOTEMPORAL_COLOCATION`, `CROSS_CASE_SHARED_IDENTIFIER`, `CDR_UNUSUAL_HOURS`, `TXN_CIRCULAR_FLOW` |

- **Seeded `fraud_patterns.json` pattern recall:** `1.00` (`4 / 4`)
- **Seeded `ground_truth.json` cross-case bridge alerts:** `3 / 3` (`UP32AB1234`, `9876543210`, `safehouse@ybl`)

## Per-Detector Measured Precision Against the 4 Seeded Clusters

| Detector | Total Alerts | Hits in Seeded Clusters | Alerts in Other Clusters | Precision vs. 4 Seeded Clusters | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `TXN_VOLUME_SPIKE` | 5 | 5 | 0 | `1.00` | Isolates `PAT-LAUNDER-001` (`+500,000` INR transfers above baseline median). |
| `TXN_RAPID_PASSTHROUGH` | 5 | 5 | 0 | `1.00` | Captures rapid high-value pass-through pairs in `PAT-LAUNDER-001`. |
| `TXN_CIRCULAR_FLOW` | 40 | 4 | 36 | `0.10` | `generate_synthetic_data.mjs` generates all 40 clusters as 5-account rings (`step -> (step+1)%5`), so all 40 rings are structurally circular. |
| `SPATIOTEMPORAL_COLOCATION` | 20 | 2 | 18 | `0.10` | Multiple clusters share cell-tower windows across the 20k uniform timeline. |
| `CDR_UNUSUAL_HOURS` | 200 | 20 | 180 | `0.10` | Uniform 7-minute step (`isoAt(index, 7)`) distributes calls evenly across 00:00-04:59 UTC for every cluster. |
| `CROSS_CASE_SHARED_IDENTIFIER` | 800 | 80 | 720 | `0.10` | Every cluster spans 25 FIRs (`1000 / 40`), so shared identifiers exist in all 40 clusters. |

## Honest Notes & Limitations

- `TXN_STRUCTURING` did not trigger on `PAT-MULE-001` because `generate_synthetic_data.mjs` routes `PAT-MULE-001` across 5 accounts in a ring with pseudo-random amounts up to ₹477,500 rather than sub-₹50k single-sink structuring; `TXN_STRUCTURING` is verified separately via dedicated unit tests in `services/graph-service/tests/test_anomaly_detector.py`.
- `CDR_CALL_BURST`, `CDR_FREQUENCY_SPIKE`, and `CDR_SIM_IMEI_SWITCHING` are likewise verified in `test_anomaly_detector.py` (the uniform `generate_synthetic_data.mjs` generator assigns 1 IMEI per person and constant 7-minute intervals).
- Precision against the 4 labeled clusters reflects the symmetry of the synthetic generator, not real-world police deployment accuracy.
