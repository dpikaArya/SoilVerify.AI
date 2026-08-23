# Soil Health Card Parameter Verification Report

- Run label: S01_example
- Dataset structure: **single_sample_single_measurement** (confirmed: True)

> **Core caveat:** Internal consistency does not establish analytical accuracy. Analytical accuracy requires comparison with an accepted reference method or laboratory.

## Overall summary

| Sample ID | Overall Status | Acceptable | Requiring Verification | Invalid | Missing | Fertility Deficiencies | Very High |
|---|---|---|---|---|---|---|---|
| S01 | ACCEPTABLE WITH VERIFICATION | 6 | 6 | 0 | 0 | 1 | 1 |

## Sample S01

**Overall status: ACCEPTABLE WITH VERIFICATION**

| Parameter | Sample Value | Unit | Assessment Range | Category | Acceptable | Internal Consistency Assessment | Recommended Action |
|---|---|---|---|---|---|---|---|
| pH | 8.82 | dimensionless | 8.7 < value <= 9.3 | Alkaline | Yes - with verification | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates.; value close to classification boundary 8.7 |  |
| EC | 191 | µS/cm | value < 800 µS/cm | Normal | Yes | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates. |  |
| OC | 1.5825 | % | value > 0.75 % | High | Yes | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates. |  |
| N | 571 | kg/ha | value > 544 kg/ha | High | Yes | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates. |  |
| P | 80.67 | kg/ha | value > 50 kg/ha | Very High | Yes | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates. |  |
| K | 416 | kg/ha | value > 337 kg/ha | High | Yes | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates. |  |
| S | 10.1 | ppm | value >= 10 ppm | Sufficient | Yes - with verification | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates.; value close to classification boundary 10 |  |
| Zn | 14.199 | mg/kg | value >= 0.6 mg/kg | Sufficient | Yes - with verification | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates.; substantially above deficiency screening threshold - verify (not an upper-limit violation); No upper permissible limit configured. | Interpret according to soil type, extraction method and applicable reference framework. |
| Fe | 10.57 | mg/kg | value >= 4.5 mg/kg | Sufficient | Yes - with verification | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates.; substantially above deficiency screening threshold - verify (not an upper-limit violation); No upper permissible limit configured. | Interpret according to soil type, extraction method and applicable reference framework. |
| Mn | 46.16 | mg/kg | value >= 3.5 mg/kg | Sufficient | Yes - with verification | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates.; substantially above deficiency screening threshold - verify (not an upper-limit violation); No upper permissible limit configured. | Interpret according to soil type, extraction method and applicable reference framework. |
| Cu | 6 | mg/kg | value >= 0.2 mg/kg | Sufficient | Yes - with verification | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates.; substantially above deficiency screening threshold - verify (not an upper-limit violation); No upper permissible limit configured. | Interpret according to soil type, extraction method and applicable reference framework. |
| B | 0.138 | ppm | value < 0.5 ppm | Deficient | Yes | Consistent - single measurement; CV: SD/CV require at least 2 valid replicates.; No upper permissible limit configured. |  |

**Major interrelationship flags:**
- pH vs Fe: pH classified 'Alkaline' while Fe is 'Sufficient' and substantially above its deficiency threshold. Recommendation: Alkaline soil reaction generally reduces availability of this element, yet the measured value is well above its deficiency threshold. Verify the result considering soil type, extraction method and the applicable reference framework. This does not declare the measurement wrong.
- pH vs Mn: pH classified 'Alkaline' while Mn is 'Sufficient' and substantially above its deficiency threshold. Recommendation: Alkaline soil reaction generally reduces availability of this element, yet the measured value is well above its deficiency threshold. Verify the result considering soil type, extraction method and the applicable reference framework. This does not declare the measurement wrong.
- pH vs Zn: pH classified 'Alkaline' while Zn is 'Sufficient' and substantially above its deficiency threshold. Recommendation: Alkaline soil reaction generally reduces availability of this element, yet the measured value is well above its deficiency threshold. Verify the result considering soil type, extraction method and the applicable reference framework. This does not declare the measurement wrong.
- pH vs Cu: pH classified 'Alkaline' while Cu is 'Sufficient' and substantially above its deficiency threshold. Recommendation: Alkaline soil reaction generally reduces availability of this element, yet the measured value is well above its deficiency threshold. Verify the result considering soil type, extraction method and the applicable reference framework. This does not declare the measurement wrong.
- pH vs P: Available P is 'Very High' on an alkaline soil where P is commonly Ca-associated. Recommendation: Very high available P should be interpreted together with fertilizer / manure history and soil reaction (acidic soils: Fe/Al bound P; alkaline/calcareous soils: Ca bound P). Verification recommendation only.

**Recommended laboratory action:** Zn: Interpret according to soil type, extraction method and applicable reference framework.; Fe: Interpret according to soil type, extraction method and applicable reference framework.; Mn: Interpret according to soil type, extraction method and applicable reference framework.; Cu: Interpret according to soil type, extraction method and applicable reference framework.

## Negative value register

None detected.

## Population level statistics

Population level statistics require multiple independent soil samples.

## Interpretive limitations

- Thresholds originate solely from thresholds.yaml; none are invented at runtime.
- Micronutrient deficiency thresholds are not upper permissible limits; no upper limits are configured unless supplied.
- CV repeatability bands are laboratory screening aids, not universal ICAR acceptance limits.
- Fertility classification, internal consistency, replicate precision, analytical plausibility and analytical accuracy remain distinct concepts throughout.
- Synthetic datasets, when used, are clearly labelled and do not represent real soil measurements.
