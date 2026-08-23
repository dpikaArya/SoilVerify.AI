# Interrelationship rules

## Principle

Soil measurements are chemically coupled. The verification agent checks each
sample's parameter set for coherence and reports one of exactly three outcomes:

| Result | Meaning | Effect on overall status |
|---|---|---|
| `verification_flag` | Combination is unusual enough to warrant laboratory confirmation | Escalates to VERIFICATION REQUIRED |
| `plausible` | Combination is coherent; noted for the record | none |
| `context_note` | Interpretive context (e.g., EC salinity framing) | never escalates |

Every finding text ends with the same discipline:
*"This does not declare the measurement wrong."*
The agent verifies internal consistency; it is not an accuracy oracle.

> Internal consistency does not establish analytical accuracy.
> Analytical accuracy requires comparison with an accepted reference method or
> laboratory.

## Rules implemented (all thresholds from YAML)

### pH vs micronutrients (Fe, Zn, Mn, Cu)

* **pH Alkaline + element substantially above deficiency threshold**
  → `verification_flag`. Rationale: alkaline soil reaction generally reduces Fe/Zn/Mn/Cu
  availability, so abundant values deserve confirmation considering soil type,
  extraction method and reference framework. (S01: all four flagged.)
* **pH Alkaline + element Deficient** → `plausible`: low availability in
  alkaline soils is expected.
* Neutral/acidic pH → no finding for this rule.

### pH vs P

* **P Very High with strongly/moderately acidic pH** → `verification_flag`
  (acid-soil P fixation makes very high reported P noteworthy).

### OC vs N

* High OC with Low N (or vice versa) → `verification_flag`; otherwise `plausible`.
  Mineralisation balance normally keeps the two aligned.

### OC vs S

Same structure as OC–N using the S deficiency boundary.

### EC (context note only)

High EC adds a salinity/sodicity interpretive note. It never changes status —
EC classification is explicitly informational.

### Micronutrient pair context notes

Documented co-behaviour notes among Zn–Cu, Zn–Mn, Fe–Mn, Fe–Cu, Cu–B and
Zn–B when both members are far above their deficiency thresholds. These are
`context_note`s by design.

## Where findings appear

* Excel `Interrelationship_Check` sheet — rule, result, observation, recommendation
* Markdown report — bullet list per sample
* `Recommendations` — actions consolidated for flagged parameters only

## Design guarantees (test-enforced)

1. No finding ever declares a measurement "wrong".
2. Context notes never alter overall status.
3. Only `verification_flag` escalates.
4. All wording derives from YAML templates where supplied.
