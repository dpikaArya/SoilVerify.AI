# User manual

## 1. Preparing your data

### CSV / Excel layout

Single-measurement dataset:

```
Sample_ID,pH,EC,OC,N,P,K,S,Zn,Fe,Mn,Cu,B
S01,8.82,191,1.5825,571,80.67,416,10.1,14.199,10.57,46.16,6,0.138
```

Triplicate dataset — add a `Replicate` column and repeat the sample:

```
Sample_ID,Replicate,pH,EC,...
T01,R1,7.3,320,...
T01,R2,7.3,322,...
T01,R3,7.4,321,...
```

### Column aliases

Common alternatives are recognised automatically (see `aliases:` in
`config.yaml`), e.g., `Sample No`, `SampleID`, `SOC`, `Org Carbon`.
Unknown extra columns (such as `Dataset_Note`) are allowed: they are carried
into Raw_Data verbatim and never assessed.

### Units

| Column | Required unit |
|---|---|
| EC | µS/cm (1:2 soil:water). dS/m is NOT auto-converted. |
| OC | % |
| N, P, K | kg/ha |
| S | ppm |
| Zn, Fe, Mn, Cu, B | mg/kg |
| pH | dimensionless |

The Data_Validation sheet prints a unit declaration table showing exactly which
unit each column was interpreted as. Nothing is ever converted silently.

## 2. Running

```powershell
$py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
Set-Location -LiteralPath "E:\Verification of Soil parameters"

& $py main.py --input path\to\data.csv --label MyLabel
& $py main.py --input book.xlsx --sheet Sheet1 --label MyLabel
& $py main.py --example      # bundled example sample
& $py main.py --demo-all     # all demonstration datasets
& $py main.py --manual       # interactive entry of one sample
```

Outputs land in `reports\`:

* `<label>_soil_health_assessment.xlsx`
* `<label>_soil_health_report.md`

## 3. Reading the report

### Soil_Health_Assessment columns

| Column | Meaning |
|---|---|
| Value Used | Validated mean for replicates; raw value otherwise |
| Category | YAML band the value falls in ("Not assessed" when unusable) |
| Acceptable | `Yes` / `Yes - with verification` / `Verify` / `No - Verify` |
| Internal Consistency Assessment | Plain-language reasoning for the verdict |
| Recommended Action | Laboratory follow-up, or "None required" |

### Overall status meanings

| Status | Meaning |
|---|---|
| ACCEPTABLE | All parameters internally consistent |
| ACCEPTABLE WITH VERIFICATION | Consistent, but some values warrant confirmation (e.g., high micronutrients) |
| VERIFICATION REQUIRED | QC or relationship flags demand repeat/reference checks |
| INCOMPLETE | One or more parameters missing — assessment cannot be concluded |

### Dataset structure detection

The system announces how it read your file:

* `single_sample_single_measurement`
* `multiple_samples_single_measurement`
* `single_sample_with_replicates`
* `multiple_samples_with_replicates`

A mixed structure is flagged "Dataset structure requires user confirmation."
and the run stops rather than guessing.

## 4. Reference-method comparison (optional)

Provide a second file with accepted reference values including `Sample_ID`:

```powershell
& $py main.py --input rapid.csv --reference reference.csv --label Validation
```

A separate workbook reports MAE, RMSE, bias, mean absolute % difference,
correlations, R² and an agreement band per parameter.

> Internal consistency does not establish analytical accuracy. Analytical
> accuracy requires comparison with an accepted reference method or laboratory.

## 5. Changing scientific behaviour

Edit `thresholds.yaml`. Examples:

* Change a P band edge → classifications update immediately.
* Set `micronutrient_verify_multiplier: 3` → only ratios ≥3× get verify notes.
* Add `analytical_noise_tolerance` per parameter → tiny negatives within the
  stated tolerance gain a context note instead of a verification flag.
* Adjust `cv_bands` rules → Triplicate_QC labels and escalations change.

No Python changes are needed for any scientific adjustment.
