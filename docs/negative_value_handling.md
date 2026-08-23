# Negative and zero value handling

## Policy

Negative concentrations are physically impossible for soil analytes. They almost
always indicate analytical or transcription problems (calibration drift, blank
correction error, dilution mistake, sign typo). The system therefore:

1. **Preserves** the negative value exactly as supplied — never converts it to
   zero, absolute value, half the detection limit, or any other imputed number.
2. Marks the cell `NEGATIVE` in Data_Validation with the observation:
   "Negative {parameter} concentration is outside the expected analytical domain."
3. Excludes the affected measurement from classification.

## Single-measurement datasets

A negative raw value makes that parameter:

* Category: **Not assessed**
* Acceptable: **No - Verify**
* Assessment: explains that a negative concentration cannot be interpreted
  without re-analysis
* Overall sample status: at least **VERIFICATION REQUIRED**

Example (bundled dataset): S05 has B = −0.12 mg/kg. Raw_Data still shows −0.12;
B is not classified; Recommendations lists the re-analysis action.

## Triplicate datasets

Per parameter of each sample:

| Negative replicates | Consequence |
|---|---|
| Exactly 1 | Verification Required; validated mean suppressed (`None`); parameter Not assessed |
| 2 or more | Critical Verification Required; mean suppressed |

The validated mean is deliberately withheld: averaging over a negative would
manufacture a plausible-looking number from an implausible measurement.
Other parameters of the same sample continue to be assessed from their own means.

Examples (bundled triplicate dataset): T04 B replicates [0.14, −0.03, 0.15];
T05 Zn replicates include two negatives. Both samples escalate to
VERIFICATION REQUIRED with the affected parameters unassessed.

## Zero results

Zero is recorded as its own status (`ZERO`) — distinct from missing — because a
reported zero may be legitimate below-reporting-limit behaviour or a placeholder.
All-zero triplicates produce:
"Verify zero against method specific reporting limit before release."
(Zn = 0 for S07 in the single-measurement dataset demonstrates this.)

## Analytical noise tolerance (optional)

Some methods legitimately produce tiny negatives near blank level. If the
laboratory declares this, set in `thresholds.yaml`:

```yaml
analytical_noise_tolerance:
  enable_per_parameter: true
  tolerances:
    Zn: 0.05      # values >= -0.05 are treated as instrument noise
```

With a tolerance configured, a negative within tolerance gains a context note
("within declared analytical noise tolerance") instead of a verification flag,
and the mean may then be used. **All tolerances ship disabled (`null`)** — the
default treats every negative as actionable.

## Where negative information appears in reports

* `Data_Validation` — per-cell NEGATIVE status rows
* `Triplicate_QC` — per-replicate status columns
* `Soil_Health_Assessment` — "Not assessed" category + "No - Verify" verdict
* `Recommendations` — consolidated negative-value register listing every
  affected sample/parameter/replicate with its review action

Nothing is deleted, rounded away or replaced anywhere in the pipeline.
