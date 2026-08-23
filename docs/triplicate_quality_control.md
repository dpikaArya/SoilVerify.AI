# Triplicate quality control

## Scope

When a dataset carries a `Replicate` column (or repeated Sample_ID rows), every
parameter of every sample is assessed from its replicate set. The expected
replicate count comes from `thresholds.yaml` (`triplicate_qc.expected_replicates`,
default 3) and mismatches are flagged, not silently absorbed.

## Per-replicate validation

Each replicate cell receives the same status vocabulary as single measurements:
VALID / ZERO / NEGATIVE / NON_NUMERIC / IMPLAUSIBLE / MISSING.

## Validated mean

The **validated sample mean** — arithmetic mean of VALID replicates only — is
the single number used everywhere downstream: classification, relationships,
correlations. It appears in `Sample_Means` and in the "Value Used" column of
Soil_Health_Assessment.

If any replicate is invalid (negative/non-numeric/missing):

* exactly one invalid → Verification Required, `validated_mean = None`
* two or more → Critical Verification Required, mean suppressed

Suppressed means are never replaced by medians or partial sums.

## Dispersion measures

For each parameter the QC sheet reports n, mean, median, sample standard
deviation (n−1 denominator) and CV%. Guards:

* mean = 0 → CV reported as not applicable rather than division by zero
* mean < 0 → CV not applicable (mean itself implausible)

## CV bands (from YAML)

Default bands and their consequences:

| Rule | Label | Consequence |
|---|---|---|
| CV% <= 5 | Excellent | none |
| 5 < CV% <= 10 | Acceptable | none |
| 10 < CV% <= 20 | Verify | note |
| CV% > 20 | Repeat analysis | escalates overall status to VERIFICATION REQUIRED |

Bands are parsed from rule strings — editing them in YAML changes labelling and
escalation behaviour without touching code.

## Zero-result flag

All replicates exactly zero ⇒ "Verify zero against method specific reporting
limit before release." (T06 P demonstrates this.)

## Worked examples (bundled dataset)

* T03 N replicates [210, 340, 260]: mean 260, CV ≈ 25.7% → Repeat analysis →
  sample status VERIFICATION REQUIRED.
* T04 B replicates [0.14, −0.03, 0.15]: one negative → B Not assessed, mean
  withheld, negative register entry.
* T05 Zn replicates with two negatives → Critical Verification Required for Zn.
* T01 all parameters tight → ACCEPTABLE WITH VERIFICATION (only Cu's high
  ratio-to-threshold triggers a screening note).

## Correlation guarantee

Correlation matrices always use one validated mean per sample. For the bundled
12-sample triplicate dataset each pair has `n_pairs = 12`, never 36 — enforced
by an automated test.
