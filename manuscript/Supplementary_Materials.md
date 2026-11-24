# Supplementary Materials for SoilVerify.AI Research Manuscript

These supplementary materials provide detailed configuration, case definitions, recomputed statistics, rule-evidence fields, and reproducibility checks. They support the main manuscript but do not add scientific validation evidence beyond what is stated there.

## S1. Configured interpretation basis

Table S1 records the configured units, categories, dependencies, reference status, and unresolved interpretation caveats extracted from `thresholds.yaml` version 2.0.0. The configuration file declares itself the single source of scientific truth and states that its contents are subject to laboratory confirmation.

**Table S1.** Configured interpretation basis.

[TABLE: supplementary_table_s1_configuration.csv]

The method dictionary assumes potentiometric pH, conductometric EC, Walkley–Black OC, Kjeldahl Total N, Olsen-type available P, ammonium-acetate K, CaCl₂/turbidimetric S, DTPA/AAS micronutrients, and hot-water boron unless a lineage field declares another method. These are software assumptions, not verified properties of the demonstration dataset. A declared method that is absent from the dictionary produces a hard `invalid_method` finding; AAS micronutrient results without a DTPA extraction declaration also produce a hard finding.

The scoring configuration defines deductions for missing cells, hard analytical errors, hard method/unit findings, replicate Verify and Repeat-analysis bands, and relationship verification flags. The weights used in the demonstration were 0.4 analytical quality, 0.2 range classification, 0.2 relationship consistency, and 0.2 replicate quality. These parameters are configurable laboratory-validation parameters and are not accuracy metrics.

## S2. Synthetic challenge case definitions

**Table S2.** Definitions of the ten synthetic challenge cases.

[TABLE: supplementary_table_s2_challenge_definitions.csv]

The cases were adjudicated by configuration or by stated task requirements. They were not adjudicated by an independent laboratory or expert panel. The operational criteria used in this manuscript were literal behavior checks: a valid cell status for V001; explicit assumption or insufficient-information handling for I001; hard mismatch findings for U001 and U002; deterministic pH 6.5 classification for B001; replicate CV computation without an analytical pass/fail claim for R001; emission of a soft relationship flag for F001; absence of a relationship verification flag for F002; insufficient-information handling for M001; and duplicate-identifier detection for D001.

Nine of ten expectations were met. M001 was not met because a row with no parameter values returned `ACCEPTABLE`, no final decision, and no recommended action. This supplementary analysis remains a synthetic operational check and must not be reported as sensitivity, specificity, or accuracy.

## S3. Recomputed group-parameter descriptive statistics

**Table S3.** Independently recomputed descriptive statistics for 60 group-parameter combinations.

[TABLE: supplementary_table_s3_replicate_statistics.csv]

Each summary used three valid numeric values from the source dataset. Mean, median, minimum, maximum, and range were computed directly; sample standard deviation used `n - 1`; coefficient of variation was computed as `sd / mean × 100`. The recomputation was performed from `validation/datasets/five_soil_samples_triplicate.csv` and did not use the inconsistent stored summary artifact.

The stored artifact inconsistency is important. `validation_results.md` reports 60 summaries with `n_valid=3`, but `validation/reports/group_parameter_descriptive_stats.json` contains entries with `n_valid=0` and no summary statistics, while the corresponding CSV contains only a header. The present table is the authoritative recomputation for this manuscript, and the discrepancy is disclosed rather than silently repaired in the repository artifacts.

## S4. CV band matrix

**Table S4.** Configured CV screening band for each sample group and parameter.

[TABLE: supplementary_table_s4_cv_band_matrix.csv]

The matrix shows 39 Excellent repeatability, 10 Acceptable repeatability, 5 Verify, and 6 Repeat analysis assignments. Boron contributed four Repeat-analysis assignments (groups 1–4), potassium and sulphur one each, and the Verify assignments were concentrated in nitrogen, phosphorus, sulphur, and boron. These labels are screening outputs under the configured bands, not analytical acceptance decisions.

## S5. Scientific rule evidence assessment

**Table S5.** Complete scientific rule evidence and expert-review requirements.

[TABLE: supplementary_table_s5_scientific_rule_evidence.csv]

All five rule groups require expert review. No rule is presented as universally valid. The EC row is especially consequential because the configured bands assume µS/cm while the demonstration dataset supplies dS/m; this conflict was retained and disclosed rather than resolved by an invented conversion.

## S6. Reproducibility and QC checklist

**Table S6.** Reproducibility and quality-control checklist for the evidence used in this manuscript.

[TABLE: supplementary_table_s6_reproducibility_qc.csv]

Reproduction commands are provided in `manuscript/README_Reproducibility.md`. The two serialized group-level pipeline runs were identical, which demonstrates deterministic behavior for that fixture under the recorded configuration. That result does not establish scientific validity, analytical accuracy, or generalization to real soil samples.

No paired laboratory and automated-instrument dataset was found in the current tree or relevant git history. Accordingly, no Bland–Altman analysis, correlation-based accuracy claim, error metric, sensitivity, specificity, precision, recall, or cost estimate is reported.
