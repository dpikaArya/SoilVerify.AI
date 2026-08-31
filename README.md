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

## SoilVerify.AI WebUI — Start and Use

The **SoilVerify.AI WebUI** is a local, browser-based interface for entering
soil-testing readings, verifying them with the **real SoilVerify.AI engine**,
and viewing the full verification result on the same page.

This is **not a mock or simulation**. When `SOILVERIFY_BACKEND=local` (the
default), every verification runs the complete deterministic SoilVerify.AI
agent pipeline (`run_pipeline`) on the entered readings and returns the genuine
engine result — overall status, per-parameter verdicts, categories,
explanations, scores and recommendations. Nothing is fabricated.

```
UI (browser) → POST /api/verify → Verification Service → SoilVerify.AI engine → Result → WebUI
```

### What the WebUI provides

* **Configurable parameters** — the form is generated from
  `thresholds.yaml` / `config.yaml` (the 12 Soil Health Card parameters and
  their reference bands). No parameter is hard-coded in the frontend.
* **Real verification** — the default backend runs the full deterministic
  SoilVerify.AI agent pipeline on the entered readings and returns the genuine
  engine result (overall status, per-parameter verdicts, categories,
  explanations, scores and recommendations). Results are never fabricated.
* **Bounded, cancellable verification** — a verification races engine
  completion against a configurable deadline (`SOILVERIFY_VERIFY_TIMEOUT_SECONDS`)
  and client-disconnect detection, so the page can never sit on
  "Verifying readings…" indefinitely. Timeouts, cancellations and engine
  errors return distinct statuses (`TIMEOUT` / `CANCELLED` / `ERROR`) and are
  **never** reported as verified / not-verified verdicts. A Cancel button and
  an elapsed-time readout make long requests observable and interruptible.
* **Sample metadata** — optional description, collection/testing dates,
  laboratory, operator, location and remarks travel with the request and are
  echoed verbatim (after server-side validation) in the result, exports and
  history.
* **CSV / JSON import with a validation preview** — upload a file, review a
  per-parameter preview plus every error/warning (unknown parameters,
  duplicates, non-numeric values are reported, never silently dropped), then
  apply it to the form. Imported data passes the same validation rules as
  manual entry.
* **Exports from the engine output** — JSON (full response), CSV
  (parameter-wise) and a print-friendly HTML report (save as PDF via the
  browser). Exports are generated from the stored engine response plus the
  submitted metadata/readings — never recomputed.
* **Local history** — every attempt (including timeouts) is recorded in a
  SQLite database (`SOILVERIFY_HISTORY_PATH`, default
  `.soilverify_history.db`) that survives server restarts. Re-open, export or
  delete past records from the UI or the API.
* **Provenance on every result** — app version, policy version
  (`thresholds.yaml` `metadata.version`) and configuration name are attached
  to each response.
* **Clearly separated service layer** — `web/services/base.py` defines the
  backend contract. Two adapters exist:
  * `LocalVerificationService` — the real engine (default).
  * `MockVerificationService` — canned, clearly-marked responses for UI
    development, enabled with `SOILVERIFY_BACKEND=mock`.
* **Same-page output** — results render without leaving the page; entered
  values stay editable so you can adjust a reading and verify again.
* **Validation in two places** — the browser validates numeric input and the
  FastAPI layer re-validates and sanitises the request (parameter names,
  finite numbers, duplicates, metadata formats).

### Step 1 — Open a terminal

Open a **PowerShell** or **Command Prompt** window.

### Step 2 — Navigate to the project

```powershell
cd "F:\Agentic AI Frameworks\SoilVerify.AI-main"
```

If your copy of the repository lives somewhere else, replace the path above
with your own project directory.

### Step 3 — Install dependencies

```powershell
python -m pip install -r requirements.txt
```

This installs the framework plus the WebUI stack (FastAPI, Uvicorn,
python-dotenv) and, for the web tests, httpx. Python 3.12+ is required.

### Step 4 — Configure environment

Everything has sensible defaults, so creating a `.env` is optional. To start
from the template:

```powershell
Copy-Item .env.example .env
```

| Variable | Default | Purpose |
|---|---|---|
| `SOILVERIFY_BACKEND` | `local` | `local` runs the real SoilVerify.AI engine; `mock` returns clearly-marked canned responses for UI development only |
| `SOILVERIFY_VERIFY_TIMEOUT_SECONDS` | `30` | Hard wall-clock deadline (seconds) for a single verification. The server abandons the attempt after this and reports a `TIMEOUT`, so the page can never sit on "Verifying readings…" indefinitely |
| `SOILVERIFY_ENGINE_MODE` | `thread` | `thread` (default) runs the engine in-process in a worker thread; `process` runs it in a disposable subprocess that is genuinely terminated on timeout/cancel and isolates crashes |
| `SOILVERIFY_HISTORY_PATH` | `.soilverify_history.db` | SQLite file used to store the verification history (see *History* below); keep it outside the repository if you prefer |
| `SOILVERIFY_HOST` / `SOILVERIFY_PORT` | `127.0.0.1` / `8000` | Address and port the WebUI binds to |

No secrets or API keys are required. `.env` is already excluded from Git by
`.gitignore`.

### Step 5 — Start the WebUI

```powershell
python -m uvicorn web.main:app --host 127.0.0.1 --port 8000
```

You should see `Uvicorn running on http://127.0.0.1:8000`. Keep this terminal
window open — the server keeps running here.

### Step 6 — Open the WebUI

Open <http://127.0.0.1:8000> in your browser. The interactive FastAPI API
documentation is at <http://127.0.0.1:8000/docs>.

## Using the WebUI

A typical session follows this flow:

```
Sample Information
        ↓
Soil Test Readings
        ↓
Import / Manual Entry
        ↓
Verify with SoilVerify.AI
        ↓
Verification Result
        ↓
History / Export
```

### 1. Sample information

The fields at the top of the page describe the sample being verified:

* **Sample ID** — optional in the UI; the page falls back to `S01` when left
  blank (the API still rejects a blank one)
* **Description / name**
* **Collection date** and **testing date**
* **Laboratory** and **operator**
* **Location / site**
* **Remarks**

All of these fields are **optional**. They are sent as `metadata` with each
verification, validated server-side (max lengths, date formats), echoed
verbatim on the result, and stored with the history record.

### 2. Soil test readings

The 12 Soil Health Card parameters (pH, EC, OC, N, P, K, S, Zn, Fe, Mn, Cu, B)
are rendered from the server's parameter definitions (`GET /api/parameters`),
which are generated from `thresholds.yaml` / `config.yaml`. For each parameter
the UI shows:

* a value field and an optional **unit** override
* the configured **reference bands / threshold** the engine will classify
  against, plus the parameter's default unit and method note

Scientific limits therefore come from the SoilVerify.AI configuration/engine,
**not** from values hard-coded in the UI. Inputs are validated in the browser
and again on the server (finite numbers, known parameter names, no duplicate
readings). Blank fields are simply not supplied: the engine reports the
verified/invalid/missing state of the supplied readings and never invents
results for parameters you did not enter.

### 3. Load example

Click **Load Example** to fill the form with the bundled `S01` sample in one
step (fetched from `GET /api/example`).

> The bundled example can legitimately return **"Not Verified"**. That is the
> **real SoilVerify.AI engine result** for that data — not a bug and not a
> timeout. Read the engine's explanation and recommended action on the result
> card to understand the outcome.

### 4. Import readings instead of typing

See *CSV / JSON import* below. Files are validated and previewed before any
data is applied to the form.

### 5. Verify with SoilVerify.AI

Click **Verify**. The request flows:

```
WebUI → POST /api/verify → Verification Service → SoilVerify.AI engine → Result → WebUI
```

While it runs, a status overlay shows the elapsed time plus a **Cancel**
button. The verification is always bounded; on completion the full engine
result renders on the same page.

### 6. Verification result

The result card shows whichever status the request produced:

* `OK` — a genuine engine result. The overall verdict is one of
  **Verified**, **Needs Review** or **Not Verified**; per-parameter verdicts
  are `Pass` / `Needs Review` / `Fail` / `Missing`. For every parameter the
  engine also provides the category, reference range, explanation, deviation,
  issues and a recommended action, plus the four scores and the standing
  limitations.
* `TIMEOUT` / `CANCELLED` / `ERROR` — **operational outcomes**, rendered as
  "Operational outcome — …" and explicitly **never** presented as a
  verified / not-verified verdict (see below).

For an engine result, review the **explanation** and **recommended action**
per parameter. The result is a verification aid that flags readings which
warrant laboratory verification — it is not a diagnosis and never overrides
laboratory judgement.

### Cancel verification

While a verification is in flight, **Cancel** (on the form and on the loading
overlay) safely stops the attempt:

* the browser aborts the in-flight `POST /api/verify` request instantly,
* the server detects the disconnect and reports `CANCELLED` (HTTP `499`),
* **no** verification verdict is produced; the page shows "Verification
  cancelled. No result was produced."

### Timeout

If the engine does not finish within `SOILVERIFY_VERIFY_TIMEOUT_SECONDS`, the
server abandons the attempt and the UI reports a `TIMEOUT` with the configured
deadline. A timeout means **no result was produced** and must **never** be
interpreted as a failed soil result.

### Clear / Reset

**Reset** clears the sample fields, all reading values, the results area and
any in-flight verification, returning the page to its initial empty state. It
does **not** delete history records.

### CSV / JSON import

1. Choose a CSV or JSON file.
2. The server parses the file and shows a per-parameter **preview**.
3. Review every validation **issue** — unknown parameters, duplicates,
   non-numeric or impossible values are reported, never silently discarded.
4. Correct anything flagged as an error (the UI refuses to apply an import
   while errors exist).
5. Apply the import, review the values, then click **Verify**.

### History

Every verification attempt is saved locally in a SQLite database
(`SOILVERIFY_HISTORY_PATH`; default `.soilverify_history.db`) and listed under
**History**. From the list you can:

* reopen a previous verification (request payload + full response),
* inspect its status and result,
* export it (JSON / CSV / HTML),
* delete individual records.

History survives server restarts.

### Export

From an `OK` result: **Export JSON** and **Export CSV** download the stored
engine response; **Print / PDF** opens the browser's print dialog (save as PDF
from there). From the History list, each record can be exported as JSON, CSV
or print-ready HTML. Every export is generated from the stored engine
response — never recomputed.

## WebUI API reference

Interactive documentation is at <http://127.0.0.1:8000/docs>.

| Route | Purpose |
|---|---|
| `GET /api/health` | Backend/mode status, app/policy provenance, configured timeout |
| `GET /api/parameters` | Parameter definitions, units and reference bands (from `thresholds.yaml`) |
| `GET /api/example` | Bundled example readings (S01) |
| `POST /api/verify` | Verify readings; returns the engine result or a distinct `TIMEOUT`/`CANCELLED`/`ERROR` outcome |
| `POST /api/import/preview` | Validate an imported CSV/JSON file and report every issue |
| `GET /api/history` | List saved verification attempts |
| `GET /api/history/{id}` | One saved attempt (request payload + full response) |
| `DELETE /api/history/{id}` | Delete one saved attempt |
| `GET /api/history/{id}/export?format=json\|csv\|html` | Export the stored response |

### `POST /api/verify` — request

The request body matches the Pydantic `VerifyRequest` / `Reading` schemas
exactly. `readings` is required with at least one entry; everything else is
optional.

```json
{
  "sample_id": "S23",
  "metadata": {
    "description": "Village field 4",
    "collection_date": "2026-01-05",
    "testing_date": "2026-01-12",
    "laboratory": "Central Soil Lab",
    "operator": "A. Sharma",
    "location": "23.5N, 77.2E",
    "remarks": "collected after monsoon"
  },
  "readings": [
    {"parameter": "pH", "value": 7.2, "unit": ""},
    {"parameter": "N", "value": 350.0, "unit": "kg/ha",
     "method": "alkaline permanganate distillation"}
  ]
}
```

Reading fields: `parameter` (required, one of the 12 canonical names), `value`
(a finite number or `null`), `unit` (optional; empty means the configured
default unit is assumed), and optional `method`, `extraction`, `instrument`
lineage. `metadata` fields are all optional (`description`, `collection_date`,
`testing_date`, `laboratory`, `operator`, `location`, `remarks`).

curl:

```bash
curl -s -X POST http://127.0.0.1:8000/api/verify \
  -H "Content-Type: application/json" \
  -d '{"sample_id":"S23","readings":[{"parameter":"pH","value":7.2,"unit":""}]}'
```

### `POST /api/verify` — response

HTTP `200` with `"status": "OK"` carries the genuine engine result. The body
matches the Pydantic `VerifyResponse` schema:

```json
{
  "request_id": "e8f2c1d4...",
  "generated_at": "2026-08-31T10:15:00.123Z",
  "latency_ms": 42,
  "backend": "soilverify_local",
  "mode": "live",
  "status": "OK",
  "provenance": {
    "app_version": "0.2.0",
    "policy_version": "2.0.0",
    "config_name": "SoilVerify.AI"
  },
  "history_id": 7,
  "verification": {
    "sample_id": "S23",
    "structure": {"type": "unknown", "confirmed": false, "note": null},
    "overall_status": {
      "code": "VERIFICATION REQUIRED",
      "verdict": "Not Verified",
      "final_decision": "Requires laboratory verification",
      "summary": "0 of 1 parameters acceptable; 1 require verification; 0 invalid; 0 missing. Final decision: Requires laboratory verification.",
      "counts": {"acceptable": 0, "requiring_verification": 1,
                 "invalid": 0, "missing": 0},
      "major_flags": [],
      "recommended_actions": []
    },
    "scores": {
      "overall_confidence_score": 61.2,
      "analytical_quality_score": null,
      "range_classification_score": null,
      "relationship_consistency_score": null,
      "replicate_quality_score": null,
      "scale_max": 100,
      "note": "Scores are configurable laboratory validation parameters."
    },
    "parameters": [
      {
        "parameter": "pH",
        "label": "pH",
        "unit": "",
        "raw_value": 7.2,
        "input_value": 7.2,
        "value_used": 7.2,
        "category": "Neutral",
        "reference_range": "6.5 - 8.7",
        "verdict": "Needs Review",
        "acceptable": "No - Verify",
        "final_decision": "Valid but chemically unusual",
        "explanation": "...",
        "recommended_action": "...",
        "deviation": [],
        "issues": []
      }
    ],
    "limitations": ["Internal consistency does not establish analytical accuracy..."],
    "metadata": {"description": "Village field 4"}
  },
  "error": null
}
```

Operational outcomes are distinct and never disguised as verification results:

| HTTP | `status` | Meaning |
|---|---|---|
| `504` | `TIMEOUT` | Exceeded `SOILVERIFY_VERIFY_TIMEOUT_SECONDS`; no result produced |
| `499` | `CANCELLED` | Client cancelled or disconnected before completion |
| `502` | `ERROR` | The engine raised an error |

In every such case `verification` is `null` and `error` (`type`, `message`,
optional `detail`, optional `timeout_seconds`) describes what happened.

### `POST /api/import/preview`

```bash
curl -s -X POST http://127.0.0.1:8000/api/import/preview \
  -H "Content-Type: application/json" \
  -d '{"format": "csv", "content": "Sample_ID,pH,EC\nS23,7.2,191\n"}'
```

Returns the parsed sample, metadata and readings plus `issues` (severity
`error` or `warning`) and `has_errors`. While errors exist the UI refuses to
apply an import.

### Import formats

* **CSV** — a header row plus one data row. Recognised metadata columns:
  `Sample_ID`, `Description`, `Collection_Date`, `Testing_Date`, `Laboratory`,
  `Operator`, `Location`, `Remarks` (case/spacing-insensitive), plus the 12
  parameter columns with their configured aliases from `config.yaml`. Blank,
  `NA`, `NULL`, `-`, `?` are treated as missing. Unrecognised columns are
  reported as warnings, never silently dropped.
* **JSON** — either a VerifyRequest-shaped object
  (`{"sample_id", "metadata", "readings": [{"parameter", "value", "unit"}]}`)
  or a flat map (`{"pH": 7.2, "N": 350, "Location": "..."}`).

## Troubleshooting

### The WebUI doesn't open

Confirm Uvicorn started without errors and that the terminal still says
`Uvicorn running on http://127.0.0.1:8000`. Then open
<http://127.0.0.1:8000> in the browser (typing `http://` explicitly can help
if your browser defaults to a search).

### Port 8000 is already in use

Start the WebUI on another port:

```powershell
python -m uvicorn web.main:app --host 127.0.0.1 --port 8001
```

Then open <http://127.0.0.1:8001>.

### "Verifying readings…" appears stuck

The implementation is bounded end-to-end — the API enforces
`SOILVERIFY_VERIFY_TIMEOUT_SECONDS`, the frontend races every request against
client cancellation (AbortController + token guard) and applies its own
safety watchdog, and the loader shows elapsed time. If the page ever looks
stuck:

1. Wait only up to the configured timeout — the attempt then ends and the page
   reports a `TIMEOUT` (never a fake result).
2. Click **Cancel Verification** — the request is aborted immediately and the
   page shows the cancellation message.
3. Check the terminal that runs Uvicorn for the `[VERIFY <request-id>]`
   lifecycle log lines.
4. Hard-refresh the page with `Ctrl+Shift+R` to load the cache-busted assets.
5. If it still misbehaves, restart Uvicorn.

A past cause of a permanent spinner was a CSS bug: `.loader-overlay`
(`display: grid; position: fixed; inset: 0`) overrode the HTML `hidden`
attribute, keeping the full-screen overlay visible and intercepting clicks.
This is fixed with `[hidden] { display: none !important; }` in
`web/static/styles.css`.

### An old version of the UI appears

The page caches its assets, so after an update use a forced refresh:
`Ctrl+Shift+R`. Asset URLs are cache-busted (`?v=…`), so a normal reload also
picks up new files once the cached page is refreshed.

### The result is "Not Verified"

This can be a **genuine SoilVerify.AI engine result** for the supplied
readings — for example the bundled `S01` example typically returns
`Not Verified`. It is not a timeout and not an error. Inspect the engine's
**explanation** and **recommended action** on the result card for each
parameter, then decide whether laboratory verification is warranted.

### API troubleshooting

Use the interactive documentation at <http://127.0.0.1:8000/docs> to call each
endpoint and inspect the exact request/response schemas.

## Stopping the WebUI

Press `Ctrl+C` in the terminal that is running Uvicorn. This stops the local
server only; it does not delete project files and does not delete your
verification history.

## WebUI tests

### Web / API tests

```powershell
python -m pytest tests -q
```

### Real-browser E2E tests

The browser suite drives the ACTUAL page with headless Edge via Playwright,
spawning real uvicorn servers (the real SoilVerify.AI engine unless a test-only
`SOILVERIFY_TEST_*` hook is set) and asserts on the live DOM/network:

```powershell
python tools\e2e_browser.py
```

Scenarios: real-engine success, user cancel of a blocked engine, server
timeout, engine error, and stale-request safety (cancel a hanging check, then
verify again — the new result must render and never be overwritten by the
cancelled attempt). Exit code 0 means every assertion passed. Current results:
**134 pytest tests passed** and **33 browser E2E assertions passed**.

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

Unit / API tests:

```powershell
python -m pytest tests -q
```

Real-browser end-to-end tests (headless Edge via Playwright):

```powershell
python tools\e2e_browser.py
```

Current results: **134 pytest tests passed** and **33 browser E2E assertions
passed**.

The 134 pytest tests cover all mandated scenarios: boundary corrections,
deficiencies, negative values (single & replicate), zero results, high CV,
missing values, all four dataset shapes, outlier handling,
correlation-on-means guarantee, the supplied S01 example,
configuration-driven behaviour, plus v2.0.0 method identity, unit
normalization, relationship-engine, scoring and final-decision tests, and the
web/API hardening suite (imports, history, exports, deadlines,
timeout/cancel/error outcomes).
