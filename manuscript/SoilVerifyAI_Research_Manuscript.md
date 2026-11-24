# Development and Evaluation of SoilVerify.AI: An AI-Assisted Framework for Soil Testing Data Verification, Physicochemical Consistency Assessment, and Evidence-Based Recommendations

## Author information

Author names, affiliations, and correspondence details were not present in the project repository and must be supplied by the project owner before journal submission.

## Abstract

**Background.** Soil Health Card reporting commonly evaluates twelve soil-test parameters, but routine interpretation can be compromised by missing method lineage, incompatible units, replicate variability, transcription errors, and unjustified confidence in internally consistent results. SoilVerify.AI was developed as a verification aid that checks data integrity, method and unit coherence, replicate precision, configured fertility bands, and soft physicochemical relationships without measuring soil chemistry or claiming analytical accuracy.

**Objective.** To document the implemented framework, characterize the evidence available in the public repository, and report reproducible software-level and demonstration-level results without conflating software correctness with scientific or analytical validation.

**Methods.** The framework was inspected at source level. A five-group, triplicate demonstration dataset containing fifteen records was processed through the complete pipeline. Sixty group-parameter descriptive summaries were independently recomputed from the source values. Ten synthetic challenge cases with predefined expected behaviors were executed. The full pytest suite was rerun. Configuration-driven scores, verification decisions, replicate statistics, and artifact provenance were extracted from executed outputs. No paired laboratory and automated-instrument dataset was available, so agreement and accuracy analyses were not performed.

**Results.** The software test suite passed (140 tests, four warnings). Two serialized pipeline runs produced identical results. All sixty recomputed group-parameter summaries had three valid values. Replicate coefficient-of-variation screening assigned 39 combinations to Excellent repeatability, 10 to Acceptable repeatability, 5 to Verify, and 6 to Repeat analysis. In the five-group demonstration, 55 of 60 parameter classifications were produced and five Total N results were reported as requiring reference specification; all five groups received a verification-required decision because of a hard Kjeldahl/Available-N identity conflict. Nine of ten synthetic challenge expectations were observed; the insufficient-information case did not produce the expected outcome. No analytical accuracy, sensitivity, specificity, real-world detection, agreement, or cost-saving result was supported by the available data.

**Conclusion.** SoilVerify.AI implements a transparent, configuration-driven verification workflow that can surface lineage conflicts, variability requiring review, and soft interpretive flags. Its current evidence base supports software-level verification and demonstration only. Scientific rule validation, paired laboratory comparison, expert adjudication, and prospective cost evaluation are required before claims of real-world performance or analytical agreement.

**Keywords:** soil testing; data verification; quality control; soil health card; method lineage; reproducibility; decision support; analytical accuracy

---

## 1. Introduction

Soil-test interpretation depends on both analytical measurement quality and the correctness of subsequent data handling. A numerically valid value may still be scientifically uninterpretable if its analytical method, extraction basis, reporting unit, or sample lineage is unknown. In the twelve-parameter Soil Health Card context [R2], this problem is amplified by differences among extraction procedures, reporting bases, and regional interpretations [R1].

SoilVerify.AI was designed as a QC and verification layer rather than as a direct soil measurement instrument or a replacement for laboratory analysis. Its stated operating principle is that internal consistency does not establish analytical accuracy. Physicochemical relationships are used only to generate soft interpretation or verification notes; they are never used to declare a measurement correct or incorrect. Parameters or forms without an authoritative supplied reference specification are reported as not assessed rather than force-classified.

This manuscript has three purposes. First, it provides a source-verified inventory of the implemented framework. Second, it reports all evidence currently available in the public repository, separating software tests, synthetic challenge behavior, and rule evidence from real-world performance. Third, it explicitly identifies unsupported claims and the studies required to convert the system from a verification aid into a scientifically validated tool.

## 2. Methods

### 2.1 Study design and evidence tiers

The evaluation design followed a tiered evidence model. Tier 1 covered software implementation and test execution. Tier 2 covered deterministic behavior on synthetic and demonstration datasets. Tier 3 covered scientific rule evidence and expert review requirements. Tier 4, analytical agreement with an accepted laboratory method, and Tier 5, measured real-world or cost outcomes, were defined but not evaluated because no suitable data existed.

The distinction between verification and validation follows established computational-research terminology [R13], and reproducibility practices follow published computational guidelines [R10]–[R12]. No claim in this manuscript is based on the `evaluation/pipeline.py` helper, which returns a static summary and does not consume its supplied arguments.

### 2.2 Framework architecture

The implemented pipeline begins with input ingestion and structure detection, followed by method and unit validation, replicate quality assessment, configured range classification, chemical relationship assessment, verification assembly, scoring, record construction, and report generation. Figure 1 shows the implemented sequence.

![Figure 1. SoilVerify.AI processing pipeline. Optional paired reference validation is separate and was not executed in this study.](figures/figure_01_pipeline.png)

The runtime entry point loads `config.yaml` and `thresholds.yaml`; `agent.yaml` is present as an architectural specification but is not consulted by the main CLI path. All scientific thresholds, scoring deductions, weights, relationship levels, and method-policy statements are declared in `thresholds.yaml` version 2.0.0, which is marked by its authors as subject to laboratory confirmation.

### 2.3 Decision hierarchy

Decisions are assembled across six conceptual layers (Figure 2). Data-integrity, method, and unit problems have higher severity than fertility classification or physicochemical relationships. Relationship outputs are limited to `verification_flag`, `interpretation_flag`, `plausible`, and `context_note`; they never alter a cell status. Final sample-level decisions take the most serious applicable parameter decision.

![Figure 2. Verification decision hierarchy. Higher-level hard errors are never overridden by lower-level soft findings.](figures/figure_02_decision_hierarchy.png)

### 2.4 Parameters, units, and configured interpretation

The framework covers pH, electrical conductivity (EC), organic carbon (OC), nitrogen (N), phosphorus (P), potassium (K), sulphur (S), zinc (Zn), iron (Fe), manganese (Mn), copper (Cu), and boron (B). Table 1 summarizes the configured interpretation basis.

**Table 1.** Configured units, categories, dependencies, and unresolved interpretation caveats for the twelve parameters.

[TABLE: table_01_parameters.csv]

The configuration uses first-match band evaluation and documents boundary conventions explicitly. Available P boundaries were corrected so that 12.4 kg/ha belongs to Medium, 22.4 kg/ha belongs to High, and Very High applies only above 50 kg/ha. Available K treats 137 and 337 kg/ha as inclusive within Medium. pH uses continuous coverage below 6.5, 6.5–8.7, and above 8.7, with values above 9.3 warranting sodicity review. Total N has no supplied fertility band and is reported as requiring reference specification.

Micronutrient thresholds are deficiency-screening limits only. No upper permissible limits are configured, so high values are not rejected solely for exceeding a deficiency threshold. Method dependence is recorded for every parameter, and unit conversions are allowed only with a recorded original unit, converted unit, factor, and reason.

### 2.5 Component inventory

**Table 2.** Implemented framework components, inputs, outputs, and source evidence.

[TABLE: table_02_components.csv]

The relationship engine applies a configured matrix with STRONG, MODERATE, and CONTEXT_DEPENDENT levels. The reporting agent writes a thirteen-sheet Excel workbook, a Markdown report, and an optional reference workbook. The optional reference-validation path can compute paired differences and agreement statistics when a reference dataset is supplied, but no such dataset was available here.

### 2.6 Data sources

The primary demonstration dataset contained fifteen records: five sample groups with three replicates each and twelve measured parameters. Identifiers containing backslashes and forward slashes were preserved exactly. Units were encoded in column names and retained in source data. The file has no analytical method, instrument, calibration, sampling-depth, sampling-date, laboratory, or adjudicated reference-label metadata; the nature of the triplicates is unspecified.

Additional repository datasets are explicitly synthetic. The challenge-case file contains ten synthetic cases with expected outcomes adjudicated by configuration or stated requirement, not by independent laboratory or expert ground truth. Table 5 summarizes eligibility and limitations.

**Table 5.** Dataset provenance and eligible use.

[TABLE: table_05_dataset_provenance.csv]

### 2.7 Evaluation procedure

The following procedures were performed for this manuscript:

1. The repository was inspected at source level, including agents, configuration, reports, tests, and documentation.
2. The full pytest suite was executed with `python -m pytest tests -q`.
3. Sixty group-parameter descriptive summaries were independently recomputed from `five_soil_samples_triplicate.csv` using sample standard deviation and coefficient of variation.
4. The fifteen-row dataset was mapped into a group-level triplicate representation using `sample_group` as `Sample_ID` and within-group indices as `Replicate`; EC was declared as `dS/m` as supplied, and no methods were invented.
5. The complete pipeline was executed twice on the mapped dataset to check serialized-result reproducibility.
6. All ten synthetic challenge cases were executed through the same pipeline and compared against their predefined expected behaviors.
7. Claim status, scientific rule evidence, and artifact consistency were extracted directly from repository documentation and generated outputs.

### 2.8 Statistical and agreement analysis

Replicate statistics used only numeric values among provided replicates. Mean and median were computed directly; sample standard deviation used `n - 1`; coefficient of variation was computed as `sd / mean × 100` only when at least two valid values and a positive mean were available. Configured CV screening bands were ≤5% Excellent, >5–10% Acceptable, >10–20% Verify, and >20% Repeat analysis. These are screening bands, not analytical acceptance limits.

No paired laboratory and automated-instrument dataset was found in the working tree or relevant git history. Therefore no mean absolute error, root-mean-square error, bias, relative difference, Pearson or Spearman correlation, Bland–Altman limits, sensitivity, specificity, precision, recall, or agreement rate was computed. For pH, percentage difference would be inappropriate even with paired data because pH is logarithmic; absolute difference would be required.

## 3. Results

### 3.1 Software verification

**Table 4.** Software verification summary.

[TABLE: table_04_software_verification.csv]

The full test suite produced `140 passed, 4 warnings in 70.16s`. Warnings concerned Starlette/httpx deprecation, use of deprecated `datetime.utcnow()`, and a SciPy near-constant-input warning. These results verify software behavior within the test suite; they do not establish scientific validity or real-world detection performance.

### 3.2 Replicate demonstration

Independent recomputation produced 60 group-parameter summaries with three valid values in every summary. The full recomputed table is in Supplementary Table S3.

**Table 6.** Configured CV screening-band distribution across 60 group-parameter combinations.

[TABLE: table_06_replicate_qc_summary.csv]

![Figure 3. Distribution of configured CV screening bands across the 60 group-parameter combinations.](figures/figure_03_cv_bands.png)

The demonstration dataset therefore contained 39 combinations in Excellent repeatability, 10 in Acceptable repeatability, 5 in Verify, and 6 in Repeat analysis. These labels are software screening outcomes under the supplied configuration, not analytical acceptance decisions.

A repository inconsistency was detected: `validation_results.md` states that all 60 stored summaries had `n_valid=3`, while the stored JSON contained `n_valid=0` for the inspected entries and the stored CSV contained only a header. The independently recomputed values in this manuscript are based on the source dataset, but the inconsistency is reported rather than silently corrected.

### 3.3 Classification, method lineage, and verification decisions

In the five-group pipeline run, 60 parameter classifications were assessed. Fifty-five were classified against supplied bands and five Total N results were reported as `Not assessed - requires reference specification`, yielding a configured range-classification score of 91.7. The method-validation layer emitted 60 soft `method_assumed` findings and five hard `method_identity_conflict` findings because the dataset’s N values were treated as Available N while the default method dictionary resolved N to Kjeldahl/Total N. Relationship processing emitted 220 `context_note` findings and no verification or interpretation flags on this dataset.

Consequently, all five groups received `VERIFICATION REQUIRED` and the final decision `Analytical method or unit inconsistency`. Recommended actions included confirming whether the laboratory intended Total N or Available N, plus replicate-review actions for parameters with configured Verify or Repeat-analysis bands.

**Table 7.** Paired laboratory versus automated-instrument comparison.

[TABLE: table_07_paired_comparison.csv]

![Figure 5. Paired laboratory–automated comparison was not eligible because no paired dataset existed.](figures/figure_05_paired_na.png)

### 3.4 Configured scores

**Figure 4.** Scores from the five-group demonstration run.

![Figure 4. Scores from the five-group demonstration run.](figures/figure_04_scores.png)

The configured scores were analytical quality 0.0, range classification 91.7, relationship consistency 100.0, and overall confidence 40.0. The analytical score was reduced to zero by configured method and replicate penalties (200.0 and 85.0, respectively; cell and relationship penalties were 0.0). Overall confidence was capped at 40 because a hard method/unit error was present. These scores are computed from configurable laboratory-validation parameters and must not be interpreted as accuracy, sensitivity, or confidence in analytical correctness.

### 3.5 Synthetic challenge execution

**Table 8.** Executed synthetic challenge cases and observed expectation status.

[TABLE: table_08_challenge_execution.csv]

Nine of ten predefined expectations were observed. The unit-incompatibility and ambiguous-EC cases produced the expected hard findings and recommended actions. The pH boundary case was deterministically classified as Neutral at 6.5. The high-variability replicate case produced a CV and configured screening band without an analytical pass/fail claim. The relationship-flag case produced a soft interpretation flag. The duplicate-identifier case was flagged and returned `INCOMPLETE`.

The insufficient-information case `M001` was not met: a row with no parameter values produced `ACCEPTABLE`, no final decision, and no recommended action. This is a functional gap requiring correction. Case `F002` met its relationship expectation because no relationship verification flag was emitted; its verification-required status arose from an unrelated N method-identity conflict.

These results are operational checks against synthetic expectations. They are not real-world validation, sensitivity, specificity, or accuracy estimates.

### 3.6 Scientific rule evidence

**Table 9.** Scientific rule evidence and expert-review requirements.

[TABLE: table_09_scientific_rules.csv]

All five rule groups require expert review. The pH classification is supported only by configuration and is context-dependent on suspension ratio and method. The Kjeldahl/Available-N identity rule is documented and implemented but lacks labelled test cases and scientific adjudication. Micronutrient deficiency screening is extraction- and crop-dependent. The EC unit issue is unresolved because configured bands assume µS/cm while the demonstration dataset supplies dS/m. Relationship rules are soft and context-dependent and have not been adjudicated for sensitivity or specificity.

The accompanying `Scientific_Rule_Evidence_Assessment.csv` preserves the complete rule-level evidence fields.

### 3.7 Reproducibility and artifact traceability

Two serialized runs of the group-mapped five-sample pipeline were identical. The main artifact sources and derivation steps are recorded in Table 10 and `Manuscript_Results_Traceability.csv`.

**Table 10.** Results-to-artifact traceability.

[TABLE: table_10_traceability.csv]

![Figure 6. Evidence tiers and claim status.](figures/figure_06_evidence_tiers.png)

## 4. Discussion

The results show that SoilVerify.AI performs a useful and transparent verification function: it preserves raw values, detects missing or conflicting lineage, refuses to classify unsupported forms, computes replicate variability without inventing acceptance limits, and emits soft interpretive notes that cannot override hard analytical problems. The framework’s most important safety property is its refusal to convert a coherent-looking dataset into an accuracy claim.

At the same time, the demonstration exposes practical interpretation limits. The N default-method conflict caused every group to require verification, which is appropriate behavior for the supplied inputs but means that the dataset cannot demonstrate successful end-to-end classification. The EC unit mismatch between configuration and dataset requires explicit laboratory confirmation before EC bands are used. Boron and several other parameters produced high CV bands under configured screening rules, but the absence of analytical acceptance limits prevents a claim that those measurements were analytically unacceptable.

The challenge suite revealed both strengths and a concrete defect. Nine expectations were met, including hard unit errors, deterministic boundaries, soft relationship behavior, and duplicate detection. The failure of `M001` shows that empty input is not yet handled as insufficient information. This defect is exactly the kind of issue that an evidence-based evaluation contract should surface rather than hide.

The evidence hierarchy in Figure 6 is deliberately conservative. Software verification is available and bounded. Synthetic challenge behavior is partially observed but not generalizable. Real-world detection, analytical accuracy, paired instrument agreement, and cost savings remain unevaluated. Published soil-testing manuals and method literature [R1], [R3]–[R8] provide context for method dependence; they do not validate this implementation. Reproducibility guidance [R10]–[R12] and verification/validation terminology [R13] inform the evaluation structure but do not supply soil-specific performance evidence. Instrumental sensing literature [R14] describes a separate technology class and is not evidence for SoilVerify.AI.

## 5. Limitations

1. No independent laboratory reference measurements were available.
2. No paired laboratory and automated-instrument dataset was available; Figure 5 and Table 7 are N/A by design.
3. No scientific sensitivity, specificity, precision, recall, accuracy, agreement rate, or confidence interval can be reported.
4. The demonstration data are synthetic or unspecified in provenance and lack method, instrument, calibration, sampling, and adjudication metadata.
5. The stored descriptive-statistics artifact conflicts with the narrative validation summary and must be regenerated before reuse.
6. The EC unit basis is unresolved between configured µS/cm bands and supplied dS/m values.
7. Total N lacks an authoritative fertility band; no threshold was invented.
8. Scientific rules require expert review and method-specific adjudication.
9. The `M001` insufficient-information case failed and requires correction.
10. `agent.yaml` is an architectural specification but is not loaded by the main runtime path.
11. `evaluation/pipeline.py` is a stub and does not provide configuration, data, or software version provenance despite the repository’s stated reproducibility requirements.
12. No measured cost savings or time savings were collected.
13. The manuscript does not claim diagnostic, regulatory, or laboratory-accreditation status.

## 6. Conclusion

SoilVerify.AI is a configuration-driven software framework for verifying soil-test data integrity, method and unit coherence, replicate variability, bounded range classification, soft physicochemical consistency notes, and verification recommendations. In this evidence review, the software test suite passed, two serialized demonstration runs were identical, 60 replicate summaries were independently recomputed, and nine of ten synthetic expectations were observed. The framework correctly identified a hard nitrogen method-identity conflict and withheld an unsupported Total N classification.

The current evidence does not support claims of analytical accuracy, real-world detection performance, instrument agreement, or cost savings. Future work should supply adjudicated laboratory datasets, resolve method and unit lineage, validate scientific rules with soil-type and crop-context metadata, repair the insufficient-information defect, regenerate inconsistent artifacts, and conduct a preregistered paired agreement study. Until then, SoilVerify.AI should be used only as a verification aid that informs human review.

## Declarations

- **Funding:** Not reported in the repository; must be completed by the authors.
- **Competing interests:** Not reported in the repository; must be completed by the authors.
- **Ethics approval:** Not applicable to software verification on synthetic data; confirm if future real samples or human-participant data are collected.
- **Data availability:** All evidence used in this manuscript is derived from the public SoilVerify.AI repository at `https://github.com/dpikaArya/SoilVerify.AI`; generated manuscript tables and figures are included under `manuscript/`.
- **Software availability:** SoilVerify.AI source code is available at the repository above. Configuration version used for this manuscript: `thresholds.yaml` 2.0.0.

## References

[R1] Government of India, Department of Agriculture and Cooperation. *Methods Manual: Soil Testing in India*. Ministry of Agriculture, Government of India, New Delhi, 2011. https://upagripardarshi.gov.in/MediaGallery/soil_testing_in_India.pdf

[R2] Government of India, Department of Agriculture and Cooperation. *Soil Health Card Scheme: Frequently Asked Questions*. Ministry of Agriculture, Government of India. https://soilhealth.dac.gov.in/files/FAQ_Final_English.pdf

[R3] A. Walkley and I. A. Black. An examination of the Degtjareff method for determining soil organic matter and a proposed modification of the chromic acid titration method. *Soil Science*, 37(1):29–38, 1934. doi:10.1097/00010694-193401000-00003

[R4] S. R. Olsen, C. V. Cole, F. S. Watanabe, and L. A. Dean. *Estimation of Available Phosphorus in Soils by Extraction with Sodium Bicarbonate*. USDA Circular 939, 1954.

[R5] B. V. Subbiah and G. L. Asija. A rapid procedure for the estimation of available nitrogen in soils. *Current Science*, 25:259–260, 1956.

[R6] J. Kjeldahl. Neue Methode zur Bestimmung des Stickstoffs in organischen Körpern. *Zeitschrift für analytische Chemie*, 22:366–382, 1883. doi:10.1007/BF01338151

[R7] W. L. Lindsay and W. A. Norvell. Development of a DTPA soil test for zinc, iron, manganese, and copper. *Soil Science Society of America Journal*, 42(3):421–428, 1978. doi:10.2136/sssaj1978.03615995004200030009x

[R8] E. O. McLean. Soil pH and lime requirement. In *Methods of Soil Analysis, Part 2*, Agronomy Monographs. 1983. doi:10.2134/agronmonogr9.2.2ed.c12

[R9] J. M. Bland and D. G. Altman. Statistical methods for assessing agreement between two methods of clinical measurement. *The Lancet*, 327(8476):307–310, 1986. doi:10.1016/S0140-6736(86)90837-8

[R10] G. K. Sandve, A. Nekrutenko, J. Taylor, and E. Hovig. Ten simple rules for reproducible computational research. *PLoS Computational Biology*, 9(10):e1003285, 2013. doi:10.1371/journal.pcbi.1003285

[R11] G. Wilson et al. Best practices for scientific computing. *PLoS Biology*, 12(1):e1001745, 2014. doi:10.1371/journal.pbio.1001745

[R12] G. Wilson et al. Good enough practices in scientific computing. *PLoS Computational Biology*, 13(6):e1005510, 2017. doi:10.1371/journal.pcbi.1005510

[R13] W. L. Oberkampf and T. G. Trucano. Verification and validation in computational fluid dynamics. *Progress in Aerospace Sciences*, 38(3):209–272, 2002. doi:10.1016/S0376-0421(02)00005-2

[R14] A. Ahmadi, M. Emami, A. Daccache, and L. He. Soil properties prediction for precision agriculture using visible and near-infrared spectroscopy: a systematic review and meta-analysis. *Agronomy*, 11(3):433, 2021. doi:10.3390/agronomy11030433

---

## Tables and figures

**Table 3.** Claim-to-evidence status from the repository claim matrix.

[TABLE: table_03_claim_evidence.csv]

**Supplementary Table S1.** Detailed configured interpretation basis.

[TABLE: supplementary_table_s1_configuration.csv]

**Supplementary Table S2.** Synthetic challenge case definitions.

[TABLE: supplementary_table_s2_challenge_definitions.csv]

**Supplementary Table S3.** Independently recomputed group-parameter descriptive statistics.

[TABLE: supplementary_table_s3_replicate_statistics.csv]

**Supplementary Table S4.** CV band matrix by sample group and parameter.

[TABLE: supplementary_table_s4_cv_band_matrix.csv]

**Supplementary Table S5.** Scientific rule evidence assessment.

[TABLE: supplementary_table_s5_scientific_rule_evidence.csv]

**Supplementary Table S6.** Reproducibility and QC checklist.

[TABLE: supplementary_table_s6_reproducibility_qc.csv]
