# Synthetic anomaly validation

Run `python scripts/evaluate_case_api_anomalies.py` from the repository root. The detector receives source records only. Expected labels are used for scoring.

## Rule checks

Each rule has one targeted positive scenario and one negative control. The scoring unit is rule presence in a scenario. These fixtures exercise thresholds and do not estimate field accuracy.

| Detector | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| call_burst | 1 | 0 | 0 | 1.00 | 1.00 |
| unusual_hours | 1 | 0 | 0 | 1.00 | 1.00 |
| device_switch | 1 | 0 | 0 | 1.00 | 1.00 |
| number_switch | 1 | 0 | 0 | 1.00 | 1.00 |
| call_frequency_spike | 1 | 0 | 0 | 1.00 | 1.00 |
| repeated_co_location | 1 | 0 | 0 | 1.00 | 1.00 |
| structuring | 1 | 0 | 0 | 1.00 | 1.00 |
| transfer_volume_spike | 1 | 0 | 0 | 1.00 | 1.00 |
| rapid_pass_through | 1 | 0 | 0 | 1.00 | 1.00 |
| circular_flow | 1 | 0 | 0 | 1.00 | 1.00 |
| shared_identifier | 1 | 0 | 0 | 1.00 | 1.00 |
| community_bridge | 1 | 0 | 0 | 1.00 | 1.00 |

## Four FIR scenarios

Scan all available records in each label's case list. A matching chronological cycle must use only labelled transactions. Descriptive group labels do not establish a money mule or organized crime.

| Seed | Result | Evidence |
|---|---|---|
| PAT-LAUNDER-001 | Partial ┬╖ return flow detected | FIR-2026-0004/TXN-0000004, FIR-2026-0044/TXN-0000044, FIR-2026-0084/TXN-0000084, FIR-2026-0124/TXN-0000124, FIR-2026-0164/TXN-0000164 |
| PAT-MULE-001 | Miss | The label describes a receiving group. A shared destination alone does not meet the rapid pass-through rule. |
| PAT-CIRCULAR-001 | Cycle detected | FIR-2026-0020/TXN-0000020, FIR-2026-0060/TXN-0000060, FIR-2026-0100/TXN-0000100, FIR-2026-0140/TXN-0000140, FIR-2026-0180/TXN-0000180 |
| PAT-PHONE-001 | Miss | A stable calling group and tower corridor do not establish repeated simultaneous tower observations. |

## Legacy CASE pairs

The legacy CDR and FIR files use CASE IDs. The transaction CSV and deployed SQL seed use FIR IDs. This offline replay uses the legacy inputs directly. Each pair is scanned independently. A hit requires a shared-identifier finding citing the labelled value's records in both cases. Precision on the seed manifests is undefined because unlabelled findings have no negative adjudication.

| Label | Outcome | Reason |
|---|---|---|
| PAT-9E5433F4 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-ECF359A2 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-3307F962 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-75A8876D | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-13857D5B | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-2F69DC68 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-9EAF9FAC | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-15FE5385 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-82A91F0F | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-F93284C9 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-B599AAFB | Detected | Both source references matched. |
| PAT-CE946CB5 | Detected | Both source references matched. |
| PAT-DD20501D | Detected | Both source references matched. |
| PAT-24834C01 | Detected | Both source references matched. |
| PAT-356071F2 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-E86C3D8B | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-6AD43768 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-CA2A3CBD | Detected | Both source references matched. |
| PAT-463833F9 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-11FDB0E8 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-84C8F67F | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-405C2EEE | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-A272CC0E | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-70722F04 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-75C9A159 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-86DC0C02 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-C78EF4C2 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-C20B94EB | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-527898A7 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-80BE6FBD | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-0DFB1BF6 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-48DA3E90 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-5226AAE5 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-1EB55A68 | Detected | Both source references matched. |
| PAT-B6C57452 | Detected | Both source references matched. |
| PAT-5763E555 | Detected | Both source references matched. |
| PAT-F045C732 | Detected | Both source references matched. |
| PAT-3DC5B12E | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-19801311 | Detected | Both source references matched. |
| PAT-4E3AD5FD | Detected | Both source references matched. |
| PAT-B569D409 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-AFFD8107 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-A3DE7B3B | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-402907FA | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-65533354 | Detected | Both source references matched. |
| PAT-C91FF96E | Detected | Both source references matched. |
| PAT-E55280B4 | Detected | Both source references matched. |
| PAT-1E7DAEC2 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-034394CB | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-83611121 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-9E18DA41 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-F94915C4 | Detected | Both source references matched. |
| PAT-6ED4A1C5 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-D1EF8E1F | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-252FAADF | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-9FE0A480 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-12F09B08 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-B8141117 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-612CF05E | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-192D1E15 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-7EED6156 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-DA4D69E3 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-8FA36585 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-66CFB5D1 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-F9B05CE0 | Detected | Both source references matched. |
| PAT-0ACBCEA5 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-460A5C2D | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-D1288204 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-565ED855 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-1145363A | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-32D4606E | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-4C8FE608 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-113DC085 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-95299957 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-3E598935 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-A1D21D27 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-F2B12844 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-935901D1 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-C887A1F6 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-0DC820B3 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-0348FE36 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-2ADAEB1E | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-9451F99C | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-F93D87F6 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-19D209B7 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-1AE60CCE | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-F51E64D4 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-798A37F0 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-1415A766 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-ABE59D85 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-839ADE59 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-86952DE2 | Miss | The cases share additional identifiers, so the unrelated-case rule abstains. |
| PAT-2E1D57F5 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-95A17C2F | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-20D61EAC | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-B285AC6E | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-C1311746 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-D2E4B861 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-F89FC80F | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-65B1F501 | Miss | Labelled identifier absent from at least one case in the available legacy observations. |
| PAT-5055EB38 | Detected | Both source references matched. |
| PAT-9D11BA05 | Miss | No transaction input with this CASE namespace. |
| PAT-81F2F5A9 | Miss | No transaction input with this CASE namespace. |
| PAT-D3E7DFFC | Miss | No transaction input with this CASE namespace. |
| PAT-5BCC0E3A | Miss | No transaction input with this CASE namespace. |
| PAT-E60600AA | Miss | No transaction input with this CASE namespace. |
| PAT-E1B24FBE | Miss | No transaction input with this CASE namespace. |
| PAT-75874CBE | Miss | No transaction input with this CASE namespace. |
| PAT-D6AC33AE | Miss | No transaction input with this CASE namespace. |
| PAT-8EF74843 | Miss | No transaction input with this CASE namespace. |
| PAT-B6A1F9CE | Miss | No transaction input with this CASE namespace. |
| PAT-429375D9 | Miss | No transaction input with this CASE namespace. |
| PAT-99CBB4DC | Miss | No transaction input with this CASE namespace. |
| PAT-BBA3207A | Miss | No transaction input with this CASE namespace. |
| PAT-9D7A845D | Miss | No transaction input with this CASE namespace. |
| PAT-02648E44 | Miss | No transaction input with this CASE namespace. |
| PAT-9BC77BA5 | Miss | No transaction input with this CASE namespace. |
| PAT-29D1FF01 | Miss | No transaction input with this CASE namespace. |
| PAT-8FD61906 | Miss | No transaction input with this CASE namespace. |
| PAT-15B4A0D0 | Miss | No transaction input with this CASE namespace. |
| PAT-12FFB4DA | Miss | No transaction input with this CASE namespace. |
| PAT-BC3C3FF5 | Miss | No transaction input with this CASE namespace. |
| PAT-C1943E46 | Miss | No transaction input with this CASE namespace. |
| PAT-3A752CBC | Miss | No transaction input with this CASE namespace. |
| PAT-AF457FBD | Miss | No transaction input with this CASE namespace. |
| PAT-3735FFC4 | Miss | No transaction input with this CASE namespace. |
| PAT-068144F0 | Miss | No transaction input with this CASE namespace. |
| PAT-63FAD104 | Miss | No transaction input with this CASE namespace. |
| PAT-1E890538 | Miss | No transaction input with this CASE namespace. |
| PAT-9D1FC210 | Miss | No transaction input with this CASE namespace. |
| PAT-A8FF0CF8 | Miss | No transaction input with this CASE namespace. |
| PAT-6792C506 | Miss | No transaction input with this CASE namespace. |
| PAT-22A58D2F | Miss | No transaction input with this CASE namespace. |
| PAT-32E921EE | Miss | No transaction input with this CASE namespace. |
| PAT-619DF107 | Miss | No transaction input with this CASE namespace. |
| PAT-205F5399 | Miss | No transaction input with this CASE namespace. |
| PAT-E8A7D415 | Miss | No transaction input with this CASE namespace. |
| PAT-AD161E61 | Miss | No transaction input with this CASE namespace. |
| PAT-931F2457 | Miss | No transaction input with this CASE namespace. |
| PAT-1734689D | Miss | No transaction input with this CASE namespace. |
| PAT-EAF86504 | Miss | No transaction input with this CASE namespace. |
| PAT-5CE47357 | Miss | No transaction input with this CASE namespace. |
| PAT-D93DE997 | Miss | No transaction input with this CASE namespace. |
| PAT-B63FD48B | Miss | No transaction input with this CASE namespace. |
| PAT-60D2FEDD | Miss | No transaction input with this CASE namespace. |
| PAT-6DA15A54 | Miss | No transaction input with this CASE namespace. |
| PAT-F0B576F1 | Miss | No transaction input with this CASE namespace. |
| PAT-F342A996 | Miss | No transaction input with this CASE namespace. |
| PAT-88A88B3C | Miss | No transaction input with this CASE namespace. |
| PAT-75D93703 | Miss | No transaction input with this CASE namespace. |

| Legacy label | Detected / labelled | Recall |
|---|---:|---:|
| SHARED_PHONE | 14/51 | 0.275 |
| SHARED_UPI | 3/50 | 0.060 |
| TRANSACTION_CHAIN | 0/49 | 0.000 |
