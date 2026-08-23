# Scientific logic of the verification system

This document explains every deterministic decision the software makes.
All numeric limits referenced here live in `thresholds.yaml`; nothing is
hard-coded in Python.

> **Standing limitation:** Internal consistency does not establish analytical
> accuracy. Analytical accuracy requires comparison with an accepted reference
> method or laboratory.

---

## 1. Range classification

### 1.1 First-match band evaluation

For each parameter, category bands are evaluated **in the order they are listed
in `thresholds.yaml`** and the FIRST matching band wins. This makes boundary
behaviour fully deterministic.

### 1.2 Corrected inequality conventions

The original specification contained inequalities that could never fire
(`>12.4 = Low`, `<50 = Very High`). These were corrected:

* P (kg/ha): `Low < 12.4` | `Medium 12.4–22.4` | `High 22.4–50` | `Very High > 50`
* K (kg/ha): `Low < 137` | `Medium 137–337` | `High > 337`
* pH: `Strongly Acidic < 5.5` | `Moderately Acidic 5.5–6.0` |
      `Slightly Acidic 6.0–6.5` | `Normal 6.5–8.7` | `Alkaline immediately above 8.70`

Band edges therefore form continuous coverage — no gaps, no double claims.
At P = 22.4 exactly, Medium wins because it is listed first; at 22.41, High applies.

### 1.3 Boundary proximity note

If a value lies within `boundary_proximity_relative_tolerance` (default 2%,
relative) of a classification boundary, a note is attached:
"Value lies within 2% of the classification boundary X; interpret with care."
Exact boundary hits do not trigger the note (they are already resolved by §1.1).

### 1.4 Micronutrient philosophy

Zn, Fe, Mn, Cu and B thresholds in the YAML are **deficiency screening
thresholds only**. They are never treated as upper permissible or toxicity
limits. When no upper limit is supplied (`upper_limit_configured: false`),
every micronutrient row reports:

    "No upper permissible limit configured."

When a value is at least `micronutrient_verify_multiplier` (default 2.0) times
its deficiency threshold, an additional recommendation is attached to interpret
the value according to soil type, extraction method and applicable reference
framework. The parameter remains analytically acceptable ("Yes - with
verification") — high micronutrient values are **never rejected** merely for
being large.

Example (sample S01): Fe = 10.57 → ratio 2.35; Zn = 14.199 → ratio 23.7;
Mn = 46.16 → ratio 13.2 (threshold 3.5); Cu = 6 → ratio 30. All four carry the
verification recommendation; none is declared invalid.

---

## 2. Replicate quality control

See `docs/triplicate_quality_control.md` for full rules. Summary:

* CV bands come from YAML rules (e.g., `CV% <= 5` → Excellent).
* Any negative replicate ⇒ that parameter's mean is NOT used
  (`validated_mean = None`) and the parameter is marked for verification;
  ≥2 negatives escalate to Critical Verification Required.
* All-zero triplicates raise a zero-result flag against the reporting limit.

## 3. Correlations use independent means only

Pearson and Spearman matrices (≥3 samples) are computed on **validated sample
means**, one row per sample. For a 12-sample × 3-replicate dataset every pair has
exactly `n_pairs = 12` — never 36. Parameters whose validated mean is unavailable
(negative replicates) drop out of affected pairs; `n_pairs` reflects this.

Guards: n < 3 → not applicable; zero-variance input → correlation suppressed
with an explanatory note instead of NaN.

Strength labels follow YAML cutoffs (e.g., |r| ≥ 0.7 strong, ≥ 0.4 moderate,
else weak).

## 4. Outlier screening

Two complementary screens, both per parameter across samples:

* **IQR screen**: below Q1 − 1.5·IQR or above Q3 + 1.5·IQR.
* **Modified z-score screen**: |0.6745·(x − median)/MAD| above the YAML cutoff
  (default 3.5). If MAD = 0 the screen notes it cannot discriminate and skips.

Outliers are flagged, never removed. Sample S08's K = 1450 kg/ha is preserved in
Raw_Data, classified Very High, and listed in Outlier_Check.

## 5. PCA (optional, ≥10 samples)

Standardised eigendecomposition (symmetric `eigh`, sign-fixed loadings),
explained-variance ratios, per-sample PC1/PC2 scores. PCA is descriptive only:
it never changes any status, count or recommendation.

## 6. Interrelationship assessment

See `docs/interrelationship_rules.md`. Findings have exactly three possible
results: `verification_flag`, `plausible`, or `context_note`. Context notes
never change overall status; verification flags do.

## 7. Reference-method validation module

Optional comparison against a reference laboratory dataset produces per-parameter
MAE, RMSE, bias (rapid − reference), mean absolute % difference, Pearson/Spearman
correlation, R², and an agreement status band from YAML
(Good ≤10%, Moderate ≤20%, else Poor). This module exists precisely because
internal consistency alone cannot establish accuracy.

## 8. Guarantees enforced by tests

1. Thresholds are configuration-driven (modifying YAML changes output).
2. Fertility deficiencies never mark a measurement invalid.
3. No finding ever declares a measurement "wrong".
4. Units are declared, never silently converted.
5. No claim of analytical accuracy anywhere in outputs.
6. Raw original columns survive into Raw_Data untouched.
7. Negative values are preserved verbatim and never imputed.
