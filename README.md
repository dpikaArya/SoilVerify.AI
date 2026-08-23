# SoilVerify.AI

An agentic AI framework for **laboratory quality control and interpretation** of
the 12 Soil Health Card soil-test parameters. It evaluates analytical metadata,
method compliance, units, extraction procedures, replicate quality, reference
based classification, physicochemical relationships, anomalies, confidence and
verification requirements — for **internal consistency, plausibility and
interrelationship coherence**, never accuracy [under-development].

## What SoilVerify.AI is — and is not

* It **is** a research and laboratory quality-control framework.
* It is **not a diagnostic system** and not a regulatory instrument.
* It does **not establish analytical accuracy** without comparison against an
  accepted reference laboratory method.
* Physicochemical relationships alone **never declare a measurement correct or
  incorrect**; they only identify observations that warrant verification.
* All scientific reference ranges are **configurable** in `thresholds.yaml`
  (nothing is hard-coded); every configuration requires **laboratory-specific
  validation before production use**.
* It distinguishes **Total N from Available N** (see the Kjeldahl rule below).
* It requires **method identity, unit and extraction information** where
  available and validates declarations against an exact method dictionary.
* It **always retains original measurement units and values** verbatim.

The system supports:

| Dataset shape | Support |
|---|---|
| Single sample, single measurement | Yes |
| Multiple samples, single measurement each | Yes |
| Single sample, triplicate measurements | Yes |
| Multiple samples, each with triplicate measurements | Yes |
| Mixed structures in one file | Detected and flagged for user confirmation |

Deterministic calculations are performed by Python; an optional LLM layer may only
phrase language around the computed facts and is forbidden from inventing,
overriding or re-computing any value, category or recommendation.

> **Standing limitation (stated wherever results appear):**
> Internal consistency does not establish analytical accuracy.
> Analytical accuracy requires comparison with an accepted reference method or laboratory.
> This framework is a verification aid, **not a diagnostic or regulatory instrument**.

---

## Installation

```powershell
python -m pip install -r requirements.txt
```

Requires Python 3.12+ with pandas, numpy, scipy and openpyxl.

## Quick start

```powershell
Set-Location <project-directory>

python main.py --example        # run the supplied example sample S01
python main.py --demo-all       # run all bundled demonstration datasets
python main.py --input data/synthetic_test_data.csv --label MyRun
python main.py --manual         # interactive single-sample entry
```

Reports are written to `reports\<label>_soil_health_assessment.xlsx` and
`reports\<label>_soil_health_report.md`.

## Input format

CSV or Excel. Recognised columns (aliases supported, see `config.yaml`):

`Sample_ID, pH, EC, OC (%), N, P, K, S, Zn, Fe, Mn, Cu, B` plus an optional
`Replicate` column for triplicate datasets.

### Analytical lineage columns (optional but recommended)

Per parameter, the framework accepts `<param>_unit`, `<param>_method`,
`<param>_extraction`, `<param>_instrument`, `<param>_ratio` (e.g. `EC_unit`,
`N_method`, `Zn_instrument`). Declared lineage is validated against the exact
laboratory method dictionary in `thresholds.yaml`.

* Undeclared method/unit → the dictionary default is assumed and a **soft,
  informational** note is attached (`method_assumed`). Assumptions are never
  treated as evidence.
* A declared value that does not match the dictionary → **hard error**
  (`invalid_method` / `invalid_extraction`).
* Blank cell in an explicit unit column → hard error (`missing_unit`).
* `mS/cm` / `mmhos/cm` for EC → hard error (`ambiguous_ec_unit`); resolve with
  the laboratory before interpretation.
* N reported in mg/kg while the framework expects kg/ha → hard error
  (`unit_mismatch`); kg/ha and mass-basis units stay distinct by design.
* AAS micronutrient results require a DTPA extraction declaration
  (`aas_without_extraction`).

### Unit handling

Original values and units are ALWAYS retained verbatim. Normalization happens
only inside the computation layer, with a conversion record:

* EC µS/cm ↔ dS/m: factor exactly 1000 (dual-reported).
* mg/kg ≡ ppm for dilute soil concentrations: numerically equivalent, original
  unit retained, no conversion performed.
* N/P/K kg/ha are NEVER converted to mg/kg or vice versa.
* pH is dimensionless; OC is %.

## The twelve parameters and their classification output

| Parameter | Exact method (dictionary default) | Unit | Classification output |
|---|---|---|---|
| pH | potentiometric, 1:2 soil:water | dimensionless | Acidic (<6.5) / Neutral (6.5–8.7) / Alkaline (>8.7) |
| EC | conductometric, 1:2 | µS/cm | Low / Normal / High (context only) |
| OC | Walkley and Black (wet oxidation) | % | Low / Medium / High |
| N | Kjeldahl digestion–distillation–titration | kg/ha | Available N: Low / Medium / High — see Kjeldahl rule below |
| P | Olsen (sodium bicarbonate, pH 8.5) | kg/ha | Low / Medium / High / Very High |
| K | neutral normal ammonium acetate extraction, flame photometer | kg/ha | Low / Medium / High |
| S | calcium chloride extraction, turbidimetric (BaCl2) | ppm (≡mg/kg) | Deficient / Sufficient |
| Zn, Fe, Mn, Cu | DTPA extraction + AAS | mg/kg (≡ppm) | Deficient / Sufficient (screening) |
| B | hot water extraction, azomethine-H | mg/kg (≡ppm) | Deficient / Sufficient (screening) |

pH bands are exactly three: values above 9.3 remain "Alkaline" with a note to
review sodicity indicators separately; no separate fertility-style sodic label
is applied.

## The Kjeldahl / Available-N rule (method identity)

Kjeldahl determines **Total** nitrogen. Available (mineralisable) N indexes use
alkaline permanganate (Subbiah–Aslam) or similar. Because this project has NO
documented laboratory-specific validation of Kjeldahl results as Available N:

* A Kjeldahl-labelled result reported as Available N raises a HARD
  `method_identity_conflict`; the value is NOT classified against Available N
  fertility bands.
* Total N itself is reported as
  **"Not assessed - requires reference specification"**: no authoritative Total
  N fertility band has been supplied to the project, so none is invented.
* Supplying a validated policy flag in `thresholds.yaml`
  (`method_identity_policy.laboratory_kjeldahl_validated_for_available_n`)
  changes this behaviour explicitly.

## Relationship engine

Pairwise chemical relationships come from a configured matrix with three
strength levels — STRONG (weight 1.0), MODERATE (0.6), CONTEXT_DEPENDENT (0.3):

* Strong: pH↔Zn/Fe/Mn/Cu, OC↔N, P↔Zn, EC↔Na-adjacent salinity pairs.
* Moderate: OC↔S, OC↔P, N↔K/S/Zn, Fe↔Mn, S↔micros, etc.
* Context-dependent: pH↔EC/K/Ca chemistry, B↔Cu, Zn↔Cu interactions, texture /
  climate dependent pairs.

Findings can be `verification_flag`, `interpretation_flag`, `plausible` or
`context_note`. **All relationship findings are soft**: they never invalidate a
measurement, never become hard errors, and never override a confirmed Level-1
analytical problem. Interpretation rules attach fixed messages such as
"Chemically plausible micronutrient constraint pattern." without declaring any
value wrong.

## Four independent scores (0–100)

1. **Analytical Quality Score** — cell-level problems, hard method/unit errors,
   replicate failures.
2. **Range Classification Score** — share of parameters that could be classified.
3. **Relationship Consistency Score** — weighted verification flags.
4. **Overall Confidence Score** — weighted combination, CAPPED at 40 whenever
   any hard analytical/method error exists (scientific hierarchy: lower levels
   must never override confirmed higher-level errors).

All deductions and weights live in `thresholds.yaml` under `scoring_config` and
are labelled *configurable laboratory validation parameters requiring
laboratory validation before external use*. Scores describe internal
verification confidence only — they are NOT accuracy metrics.

## Final decision categories (exact strings)

Per parameter and per sample:

* `Valid and chemically consistent`
* `Valid but chemically unusual`
* `Valid with contextual warning`
* `Requires laboratory verification`
* `Analytical method or unit inconsistency`

## Scientific hierarchy (precedence)

1. Analytical method compliance
2. Instrument and calibration quality
3. Replicate precision
4. Reference range classification
5. Pairwise chemical relationships
6. Multivariate soil profile consistency
7. External context

A lower level must never override a confirmed higher-level analytical error.

## Agent architecture

Eight deterministic agents form the pipeline (behaviour contract in
`agent.yaml`); each one's scientific rules live in `thresholds.yaml`.

| Agent | Responsibility |
|---|---|
| **Data Validation Agent** | Ingests wide/long CSV or Excel input, canonicalises the 12 parameter columns, and performs per-cell integrity checks: numeric parsing, missing-value preservation (never imputed), negative/zero/impossible values, duplicates, sample-identifier validity and dataset-structure detection. It never modifies data. |
| **Method Validation Agent** | Validates declared analytical lineage (unit, method, extraction, instrument) against the exact laboratory method dictionary; assumes dictionary defaults with soft informational notes when nothing is declared; raises hard errors for invalid methods/units, ambiguous EC units, AAS-without-DTPA results and the Kjeldahl-labelled-Available-N identity conflict; normalizes units internally while retaining originals. |
| **Range Classification Agent** | Assigns fertility or soil-reaction categories from configured reference bands using deterministic first-match evaluation, annotates boundary proximity and high micronutrient ratios, refuses to classify structures marked `requires_reference_specification`, and never invents thresholds. |
| **Replicate Quality Agent** | Computes per sample/parameter replicate statistics (mean, median, SD, CV%, range; relative difference for two replicates), applies parameter-specific precision bands, blocks validated means whenever any replicate is invalid, and escalates multi-replicate failures. |
| **Chemical Relationship Agent** | Evaluates the configured pairwise relationship matrix (STRONG / MODERATE / CONTEXT_DEPENDENT) plus fixed interpretation rules across all 12 parameters; it emits verification flags, interpretation messages, plausible confirmations and context notes only — all soft warnings that can never invalidate a measurement. |
| **Statistical Analysis Agent** | Produces population-level statistics for multi-sample datasets only: Pearson/Spearman correlations on independent validated means, IQR and modified z-score outlier screening, and optional descriptive PCA; it guards against small-sample misuse and never removes outliers. |
| **Verification Agent** | Integrates every finding from the other agents under the scientific hierarchy, assigns per-parameter and per-sample status together with the five exact final-decision categories, enforces the hard-error cap on confidence, and consolidates recommended laboratory actions. |
| **Reporting Agent** | Renders the fixed 13-sheet Excel workbook and a human-readable Markdown report exactly from computed facts, including scores, method validation, relationship findings and the full verification-record data model, with inapplicable sections explicitly marked "Not applicable for this dataset.". |

An optional LLM layer may narrate these computed facts but is forbidden from
inventing thresholds, modifying data, re-computing results or claiming accuracy.

## Output workbook (fixed sheet order)

1. `Raw_Data` — original rows preserved exactly (trail-of-original-columns guarantee)
2. `Data_Validation` — per-cell statuses, duplicate/identifier checks, unit declarations
3. `Method_Validation` — declared vs assumed lineage, normalization records, hard/soft findings
4. `Triplicate_QC` — CV%, SD, relative difference (%), precision status (or "Not applicable")
5. `Sample_Means` — validated means used everywhere downstream
6. `Soil_Health_Assessment` — one row per parameter with Category, Acceptable verdict, **Final Decision**, action
7. `Interrelationship_Check` — relationship findings (all soft)
8. `Correlation_Matrix` — Pearson/Spearman on independent validated means (≥3 samples)
9. `Outlier_Check` — IQR + modified z-score screens (≥3 samples)
10. `Overall_Summary` — counts, overall status, sample-level Final Decision
11. `Quality_Scores` — the four independent scores plus components
12. `Recommendations` — consolidated laboratory actions and negative-value register
13. `Verification_Records` — full data-model record per parameter per replicate

Sheets that do not apply to a dataset shape contain exactly:
"Not applicable for this dataset."

## Overall status hierarchy

`INCOMPLETE` > `VERIFICATION REQUIRED` > `ACCEPTABLE WITH VERIFICATION` > `ACCEPTABLE`

## Limitations (must accompany every result)

* Thresholds originate solely from `thresholds.yaml`; nothing is invented at runtime.
* Items marked `requires_reference_specification` (Total N bands; several
  two-replicate precision limits; mS/cm conversion status) are reported as
  **"Not assessed - requires reference specification"** until an authoritative
  source supplies them.
* Micronutrient thresholds are deficiency screening thresholds only — never
  upper permissible limits.
* No output may be presented as a diagnosis, a fertiliser prescription or a
  claim of analytical accuracy.

## Scientific source of truth

Every threshold lives in `thresholds.yaml`. No category, limit, CV band,
method alias, relationship rule, score deduction or decision string is
hard-coded in Python. Editing the YAML immediately changes behaviour (verified
by test `test_thresholds_are_configuration_driven`).

## Documentation

* `docs/scientific_logic.md` — six-layer logic, classification, statistics, guarantees
* `docs/user_manual.md` — preparing inputs, running, reading reports
* `docs/negative_value_handling.md` — zero/negative value policy
* `docs/triplicate_quality_control.md` — replicate QC rules
* `docs/interrelationship_rules.md` — every relationship rule and its outcomes

## Tests

```powershell
python -m pytest tests -q
```

99 tests cover all mandated scenarios: boundary corrections, deficiencies,
negative values (single & replicate), zero results, high CV, missing values,
all four dataset shapes, outlier handling, correlation-on-means guarantee,
the supplied S01 example, configuration-driven behaviour, plus v2.0.0 method
identity, unit normalization, relationship-engine, scoring and final-decision
tests.
