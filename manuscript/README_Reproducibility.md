# Reproducibility README

## Scope

This directory contains the manuscript, supplementary materials, generated tables, generated figures, evidence registers, and a script that regenerates the tables and figures directly from the SoilVerify.AI repository source.

The manuscript deliberately separates:

1. software verification;
2. synthetic and demonstration behavior;
3. scientific rule evidence requiring expert review;
4. analytical agreement, which was not evaluated;
5. real-world and cost outcomes, which were not evaluated.

## Verified environment

The following versions were observed during manuscript preparation:

- Python 3.14.7
- pandas 3.0.5
- numpy 2.5.2
- scipy 1.18.1
- pytest 9.1.1
- python-docx 1.2.0
- matplotlib available
- PyYAML available

Runtime dependencies are declared in `requirements.txt`. Figure generation additionally requires `matplotlib`; DOCX generation requires `python-docx`.

## Commands

Run from the repository root:

```powershell
python -m pytest tests -q
python manuscript/reproduce_manuscript_assets.py
python manuscript/build_docx.py
```

`reproduce_manuscript_assets.py` reads `validation/datasets/five_soil_samples_triplicate.csv` and `validation/challenge/challenge_cases.json`, executes the pipeline twice for reproducibility, recomputes 60 descriptive summaries, executes the ten challenge cases, and writes:

- `manuscript/tables/table_01_parameters.csv` through `manuscript/tables/table_10_traceability.csv`
- `manuscript/tables/supplementary_table_s1_configuration.csv` through `manuscript/tables/supplementary_table_s6_reproducibility_qc.csv`
- `manuscript/tables/Scientific_Reference_Register.csv`
- `manuscript/tables/Scientific_Rule_Evidence_Assessment.csv`
- `manuscript/tables/Manuscript_Results_Traceability.csv`
- `manuscript/figures/figure_01_pipeline.png` through `manuscript/figures/figure_06_paired_na.png`
- compact evidence outputs under `manuscript/evidence/`

`build_docx.py` writes:

- `manuscript/SoilVerifyAI_Research_Manuscript.docx`
- `manuscript/Supplementary_Materials.docx`
- `%USERPROFILE%\Desktop\SoilVerifyAI_Research_Manuscript.docx`

## Evidence outputs

The regenerated evidence outputs are:

- `manuscript/evidence/reproducibility_check.json`: two-run serialized comparison.
- `manuscript/evidence/five_group_scores.json`: four configured scores and diagnostic components.
- `manuscript/evidence/independent_replicate_summary.csv`: 60 recomputed group-parameter summaries.
- `manuscript/evidence/challenge_execution.json`: observed outputs for the ten synthetic challenge cases.

These are compact generated outputs. The full pipeline result bundles are large and are not included.

## Key numeric results

- Software tests: `140 passed, 4 warnings in 70.16s`.
- Two serialized group-level pipeline runs: identical.
- Recomputed replicate summaries: 60 rows, each with `n=3`.
- CV screening bands: 39 Excellent, 10 Acceptable, 5 Verify, 6 Repeat analysis.
- Five-group classifications: 55 of 60 classified, 5 requiring reference specification.
- Scores: analytical quality 0.0, range classification 91.7, relationship consistency 100.0, overall confidence 40.0.
- Challenge expectations observed: 9 of 10.
- Paired laboratory-automated comparison: N/A.

## Known issues and disclosure requirements

1. `validation_results.md` states that stored replicate summaries had `n_valid=3`, but the stored JSON entries inspected have `n_valid=0` and the stored CSV has only a header. The manuscript uses an independent recomputation and discloses the discrepancy.
2. `M001` did not meet its expected insufficient-information outcome.
3. The configured EC bands assume µS/cm while the validation dataset supplies dS/m. The conflict is disclosed and no conversion claim is made.
4. Total N has no supplied fertility band; the software reports it as requiring reference specification.
5. `agent.yaml` is not loaded by the main runtime path.
6. `evaluation/pipeline.py` is a stub and does not consume its arguments.
7. No independent laboratory reference data, adjudicated labels, paired instrument data, or cost data exist in the repository.

## Interpretation limits

Do not report any of the following from the current evidence:

- analytical accuracy;
- sensitivity, specificity, precision, recall, or false-positive/false-negative rates;
- real-world detection performance;
- laboratory-versus-instrument agreement;
- Bland–Altman limits or correlation-based accuracy claims;
- pH percentage difference;
- cost or time savings;
- scientific rule validation.

SoilVerify.AI is documented here as a verification and QC aid. It does not measure soil chemistry, replace laboratory analysis, or establish analytical correctness.
