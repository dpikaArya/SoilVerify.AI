# Scientific logic of SoilVerify.AI

This document explains every deterministic decision the software makes.
All numeric limits, method definitions, relationship rules and score weights
live in `thresholds.yaml`; nothing is hard-coded in Python.

> **Standing limitation:** Internal consistency does not establish analytical
> accuracy. Analytical accuracy requires comparison with an accepted reference
> method or laboratory. This framework is a verification aid, not a diagnostic
> or regulatory instrument.

---

## 0. The six-layer framework

| Layer | Question answered | Where |
|---|---|---|
| L1 Analytical QC & data integrity | Is each value internally valid (numeric, non-negative, plausible)? | Data Validation Agent |
| L2 Method & unit compliance | Was a defensible analytical method declared/assumed, in a coherent unit? | Method Validation Agent |
| L3 Replicate precision | Do replicates agree within configured bands? | Replicate Quality Agent |
| L4 Reference range classification | Where does the value fall relative to configured screening bands? | Range Classification Agent |
| L5 Pairwise chemical relationships | Are parameter combinations chemically coherent? | Chemical Relationship Agent |
| L6 Verification & decision assembly | What follows, at what severity, and what should be verified? | Verification Agent + scores + records |

Precedence rule (`scientific_hierarchy` in thresholds.yaml): a lower level must
never override a confirmed higher-level analytical error.

## 1. Exact laboratory method dictionary

`method_dictionary` defines one exact default method per parameter
(potentiometric pH 1:2; conductometric EC; Walkley–Black OC; Kjeldahl N;
Olsen P; ammonium-acetate K by flame photometer; CaCl2/turbidimetric S;
DTPA + AAS Zn/Fe/Mn/Cu; hot-water + azomethine-H B) plus recognised aliases.

* No declaration → dictionary default assumed; soft informational note only.
* Declaration not in the dictionary → hard `invalid_method`.
* AAS micro result without DTPA extraction declaration → hard error.

### 1.1 Kjeldahl / Available-N identity policy

Kjeldahl determines Total N. With
`laboratory_kjeldahl_validated_for_available_n: false`, a Kjeldahl-labelled
result reported as Available N raises a HARD `method_identity_conflict`;
the value never enters Available-N fertility bands and is resolved to Total N,
which is reported as **"Not assessed - requires reference specification"**
because no authoritative Total N band has been supplied. Declaring an available-N
index method (e.g. alkaline permanganate) or declaring the form as Total N
(`TOTAL_N` column) avoids the conflict.

## 2. Unit normalization

Original value AND unit are always retained verbatim; conversions happen only
in the computation layer and produce conversion records:

* EC µS/cm ↔ dS/m factor exactly 1000; dual reporting.
* mg/kg ≡ ppm numerically for dilute soil concentrations — original unit kept.
* N/P/K kg/ha never inter-converted with mass-basis units (hard `unit_mismatch`).
* `mS/cm` / `mmhos/cm` → hard `ambiguous_ec_unit`.

## 3. Common sample preparation

`common_sample_preparation` records representative sampling, controlled air
drying, 2 mm sieving, unique sample IDs and metadata recording as shared
assumptions; per-parameter overrides are allowed where declared.

## 4. Range classification

### 4.1 First-match band evaluation

Bands are evaluated **in thresholds.yaml order**; first match wins. Corrected
conventions: P Low <12.4 / Medium 12.4–22.4 / High 22.4–50 / Very High >50;
K Low <137 / Medium 137–337 / High >337; pH exactly three bands —
Acidic <6.5, Neutral 6.5–8.7, Alkaline >8.7 (values above 9.3 stay Alkaline
with a review-sodicity note).

### 4.2 Boundary proximity

Within 2% (relative) of a boundary a care note is attached; exact hits do not
trigger it.

### 4.3 Micronutrient philosophy

Deficiency screening thresholds only; never upper limits ("No upper permissible
limit configured."). Values ≥2× threshold get an interpret-with-context
recommendation but are never rejected for being large.

### 4.4 Requires-reference-specification

Parameters/forms without an authoritative source (Total N; some two-replicate
precision limits) classify as "Not assessed - requires reference specification"
with `reference_status` set — never invented thresholds.

## 5. Replicate quality control

CV/SD bands from YAML. Any negative replicate blocks the validated mean;
≥2 negatives escalate. Two-replicate sets use relative difference:
`|a−b| / ((a+b)/2) × 100`. Per-parameter precision requirements live under
`precision_requirements`; those without authoritative limits are marked
`requires_reference_specification` and use configured screening bands only.

## 6. Correlations on independent means

Pearson/Spearman matrices (≥3 samples) use validated sample means — n_pairs
equals sample count, never replicate count. Zero-variance inputs suppress with
a note instead of NaN.

## 7. Outlier screening

IQR (Q1−1.5·IQR, Q3+1.5·IQR) and modified z-score (MAD-based, cutoff from YAML).
Outliers flagged, never removed. PCA (≥10 samples) is descriptive only.

## 8. Relationship engine

A configured matrix assigns every pair one of STRONG (weight 1.0), MODERATE
(0.6), CONTEXT_DEPENDENT (0.3). Per-pair logic evaluates category/value
combinations and emits findings:

* `verification_flag` — verify-recommendation patterns (e.g. alkaline pH while a
  micronutrient sits far above its deficiency threshold).
* `interpretation_flag` — fixed interpretation messages such as
  "Chemically plausible micronutrient constraint pattern.",
  "Consistent low organic carbon and nitrogen status.",
  "Potential P Zn interaction requiring agronomic interpretation.",
  "Review soil redox and drainage context if available."
* `plausible` — consistent pairs (recorded, no consequence).
* `context_note` — matrix-level context rows; also used when a partner
  parameter is unclassified (e.g. N during an identity conflict).

**All relationship findings are soft**: they can recommend verification but can
never invalidate a measurement or override Levels 1–3 problems. The framework
never declares a measurement "wrong".

## 9. Four independent scores

From `scoring_config` only:

1. Analytical Quality = 100 − cell penalties − hard method/unit penalties −
   replicate failures.
2. Range Classification = share of parameters classifiable against supplied
   reference bands.
3. Relationship Consistency = 100 − weighted verification-flag penalties.
4. Overall Confidence = weighted combination, CAPPED at the
   `hard_analytical_error` deduction (default 40) whenever any hard
   analytical/method error exists.

Weights/deductions are labelled *configurable laboratory validation parameters*
— they require laboratory validation before external use and are NOT accuracy
metrics.

## 10. Final decision categories

Exact strings from `final_decision_categories`: Valid and chemically consistent /
Valid but chemically unusual / Valid with contextual warning /
Requires laboratory verification / Analytical method or unit inconsistency.
Sample-level decision takes the most serious parameter decision in hierarchy
order.

## 11. Verification data model

Every parameter × replicate produces a record containing sample/replicate IDs,
raw value, unit, normalized value, declared vs assumed lineage, validation
status, classification, findings, final decision and action keys — emitted to
the `Verification_Records` sheet.

## 12. Guarantees enforced by tests

1. Thresholds are configuration-driven (modifying YAML changes output).
2. Fertility deficiencies never mark a measurement invalid.
3. No finding ever declares a measurement "wrong".
4. Units are declared, never silently converted; originals retained.
5. No claim of analytical accuracy anywhere in outputs.
6. Raw original columns survive into Raw_Data untouched.
7. Negative values are preserved verbatim and never imputed.
8. Soft relationship warnings never become hard errors.
9. Hard method/unit errors cap the Overall Confidence Score.
10. Parameters lacking reference specifications are reported as such, never
    force-classified.
