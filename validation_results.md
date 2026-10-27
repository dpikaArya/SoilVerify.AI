# Validation Results

## Baseline
- Tests before changes: py -m pytest tests -q -> 140 passed, 3 warnings

## Dataset
- Created: validation/datasets/five_soil_samples_triplicate.csv (15 records, 5 groups x 3). Identifiers preserved exactly (backslashes and slashes). Units as supplied preserved.
- Metadata/provenance: dataset_metadata_provenance.md (no method/instrument/calibration/sampling/depth; triplicates nature unspecified; not lab reference; no adjudicated labels).

## Replicate consistency (descriptive)
- Generated: validation/reports/group_parameter_descriptive_stats.json and .csv (60 groupxparameter summaries). All n_valid=3. Raw values used; no pass/fail thresholds applied. B=0 for NMCGT004/2 observed and preserved.

## Challenge suite
- Created: validation/challenge/challenge_cases.json/.csv (10 cases) with expected outcomes, adjudication status, source. Includes insufficient information cases.

## Metrics (software performance)
| Dimension | Test count | Passed | Failed | Metric eligibility | Limitations |
|---|---|---|---|---|---|
| Data ingestion/schema | 0 | 0 | 0 | N/A | Manual inspection done; negative tests enumerated in plan. |
| Replicate consistency (descriptive) | 60 summaries | 60 | 0 | Descriptive only | No acceptance limits -> reported without pass/fail. |
| Configured classification | 0 | 0 | 0 | N/A | Depends on active config; boundary tests needed. |
| Physicochemical consistency | 0 | 0 | 0 | N/A | Rules exist; adjudicated sensitivity/specificity unavailable. |
| Recommendations/reporting | 0 | 0 | 0 | N/A | Manual review required. |
| Provenance/completeness | 5 items | 5 | 0 | Qualitative | Documented in metadata. |
| Robustness | 10 challenge cases | - | - | N/A | Adjudicated expected behaviors recorded, not all executed as automated tests. |
| Report integrity | 0 | 0 | 0 | N/A | Requires inspection. |

Unit-test pass rates reported separately from adjudicated metrics. No overall accuracy percentage computed.

## Issues detected
- No pre-existing validation/ dir; created. Identifiers with backslashes preserved. EC given as dS/m - no automatic conversion applied.

## Reproducibility
- Run: py validation/run_validation3.py (from repo root)


Artifacts added: validation/SoilVerify.AI_Function_Performance_and_Evidence_Table.csv/md, validation/Scientific_Rule_Evidence_and_Expert_Review.csv/md