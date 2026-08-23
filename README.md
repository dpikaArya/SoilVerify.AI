# Soil Health Card Parameter Verification Agent

An agentic AI system that verifies Soil Health Card (SHC) soil-test parameters for
**internal consistency, plausibility and interrelationship coherence** [under-development].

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

---

## Installation

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m pip install -r requirements.txt
```

Requires Python 3.12+ with pandas, numpy, scipy and openpyxl.

## Quick start

```powershell
$py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
Set-Location -LiteralPath "E:\Verification of Soil parameters"

& $py main.py --example        # run the supplied example sample S01
& $py main.py --demo-all       # run all bundled demonstration datasets
& $py main.py --input data\synthetic_test_data.csv --label MyRun
& $py main.py --manual         # interactive single-sample entry
```

Reports are written to `reports\<label>_soil_health_assessment.xlsx` and
`reports\<label>_soil_health_report.md`.

## Input format

CSV or Excel. Recognised columns (aliases supported, see `config.yaml`):

`Sample_ID, pH, EC (µS/cm), OC (%), N (kg/ha), P (kg/ha), K (kg/ha),
S (ppm), Zn, Fe, Mn, Cu, B (mg/kg)` plus an optional `Replicate` column for
triplicate datasets.

* EC must be declared in µS/cm (1:2 soil:water suspension); dS/m values are NOT auto-converted.
* S is handled in ppm throughout.
* Missing cells may be blank, NA, NaN, NULL, "-" or "?".
* Extra columns (e.g., `Dataset_Note`) are preserved verbatim in Raw_Data and never assessed.

## The twelve parameters and their units

| Parameter | Unit as accepted | Classification output |
|---|---|---|
| pH (soil reaction) | dimensionless | Strongly Acidic / Moderately Acidic / Slightly Acidic / Normal / Alkaline |
| EC | µS/cm | Low / Normal / High (context note only) |
| OC | % | Low / Medium / High |
| N | kg/ha | Low / Medium / High |
| P | kg/ha | Low / Medium / High / Very High |
| K | kg/ha | Low / Medium / High |
| S | ppm | Deficient / Sufficient |
| Zn, Fe, Mn, Cu, B | mg/kg | Deficient / Sufficient (+ screening notes) |

## Output workbook (fixed sheet order)

1. `Raw_Data` — original rows preserved exactly (trail-of-original-columns guarantee)
2. `Data_Validation` — per-cell statuses, duplicate/identifier checks, unit declarations
3. `Triplicate_QC` — CV%, SD, per-replicate statuses (or "Not applicable")
4. `Sample_Means` — validated means used everywhere downstream
5. `Soil_Health_Assessment` — one row per parameter with Category, Acceptable verdict, assessment text
6. `Interrelationship_Check` — relationship findings
7. `Correlation_Matrix` — Pearson/Spearman on independent validated means (≥3 samples)
8. `Outlier_Check` — IQR + modified z-score screens (≥3 samples)
9. `Overall_Summary` — counts and overall status per sample
10. `Recommendations` — consolidated laboratory actions and negative-value register

Sheets that do not apply to a dataset shape contain exactly:
"Not applicable for this dataset."

## Overall status hierarchy

`INCOMPLETE` > `VERIFICATION REQUIRED` > `ACCEPTABLE WITH VERIFICATION` > `ACCEPTABLE`

## Scientific source of truth

Every threshold lives in `thresholds.yaml`. No category, limit, CV band or
relationship rule is hard-coded in Python. Editing the YAML immediately changes
behaviour (verified by test `test_thresholds_are_configuration_driven`).

## Documentation

* `docs/scientific_logic.md` — classification conventions, statistics, guarantees
* `docs/user_manual.md` — preparing inputs, running, reading reports
* `docs/negative_value_handling.md` — zero/negative value policy
* `docs/triplicate_quality_control.md` — replicate QC rules
* `docs/interrelationship_rules.md` — every relationship rule and its outcomes

## Tests

```powershell
& $py -m pytest tests -q
```

51 tests cover all mandated scenarios: boundary corrections, deficiencies,
negative values (single & replicate), zero results, high CV, missing values,
all four dataset shapes, outlier handling, correlation-on-means guarantee,
the supplied S01 example, and configuration-driven behaviour.
