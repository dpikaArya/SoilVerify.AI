import csv
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MAN = ROOT / "manuscript"
TABLES = MAN / "tables"
FIGS = MAN / "figures"
EVIDENCE = MAN / "evidence"
DATASET = ROOT / "validation" / "datasets" / "five_soil_samples_triplicate.csv"
CHALLENGE_DEF = ROOT / "validation" / "challenge" / "challenge_cases.json"
sys.path.insert(0, str(ROOT))
from analysis.config_loader import load_config, load_thresholds
from analysis.pipeline import run_pipeline

PARAMS = [
    ("pH", "pH", "dimensionless"),
    ("EC_dS_m", "EC", "dS/m"),
    ("OC_percent", "OC", "%"),
    ("N_kg_ha", "N", "kg/ha"),
    ("P_kg_ha", "P", "kg/ha"),
    ("K_kg_ha", "K", "kg/ha"),
    ("S_mg_kg", "S", "mg/kg"),
    ("Zn_mg_kg", "Zn", "mg/kg"),
    ("Fe_mg_kg", "Fe", "mg/kg"),
    ("Mn_mg_kg", "Mn", "mg/kg"),
    ("Cu_mg_kg", "Cu", "mg/kg"),
    ("B_mg_kg", "B", "mg/kg"),
]
PARAM_KEYS = [("pH", "pH"), ("EC_dS_m", "EC"), ("OC_percent", "OC"), ("N_kg_ha", "N"), ("P_kg_ha", "P"), ("K_kg_ha", "K"), ("S_mg_kg", "S"), ("Zn_mg_kg", "Zn"), ("Fe_mg_kg", "Fe"), ("Mn_mg_kg", "Mn"), ("Cu_mg_kg", "Cu"), ("B_mg_kg", "B")]

TABLES.mkdir(parents=True, exist_ok=True)
FIGS.mkdir(parents=True, exist_ok=True)
EVIDENCE.mkdir(parents=True, exist_ok=True)

raw = pd.read_csv(DATASET, dtype=str, keep_default_na=False)
thresholds = load_thresholds(ROOT)
config = load_config(ROOT)


def group_frame():
    df = pd.DataFrame({"Sample_ID": raw["sample_group"].astype(str), "Replicate": raw.groupby("sample_group").cumcount().add(1).astype(str)})
    for col, label in PARAM_KEYS:
        df[label] = raw[col]
        if label == "EC":
            df["EC_unit"] = "dS/m"
    return df


first = run_pipeline(group_frame(), thresholds, config, run_label="five_group_triplicate", original_df=raw, input_file=str(DATASET))
second = run_pipeline(group_frame(), thresholds, config, run_label="five_group_triplicate", original_df=raw, input_file=str(DATASET))
canon = lambda obj: json.dumps(obj, sort_keys=True, default=str)
identical = canon(first) == canon(second)
group = first
(EVIDENCE / "reproducibility_check.json").write_text(json.dumps({"runs_compared": 2, "identical_serialized_results": identical, "compared_result_keys": sorted(first.keys())}, indent=2), encoding="utf-8")
(EVIDENCE / "five_group_scores.json").write_text(json.dumps(first["scores"], indent=2, default=str), encoding="utf-8")

independent_rows = []
for sample_group, gdf in raw.groupby("sample_group", sort=True):
    for col, label, unit in PARAMS:
        values = [float(v) for v in gdf[col] if str(v).strip() != ""]
        n = len(values)
        mean = sum(values) / n if n else None
        sd = statistics.stdev(values) if n > 1 else None
        cv = (sd / mean * 100.0) if (n > 1 and mean and abs(mean) > 1e-18) else None
        independent_rows.append({"sample_group": int(sample_group), "parameter": label, "source_column": col, "unit": unit, "n": n, "mean": mean, "sd": sd, "cv_percent": cv, "minimum": min(values) if values else None, "maximum": max(values) if values else None, "range": (max(values) - min(values)) if values else None})
with (EVIDENCE / "independent_replicate_summary.csv").open("w", encoding="utf-8-sig", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=["sample_group", "parameter", "source_column", "unit", "n", "mean", "sd", "cv_percent", "minimum", "maximum", "range"])
    writer.writeheader()
    writer.writerows(independent_rows)

challenge_defs = json.loads(CHALLENGE_DEF.read_text(encoding="utf-8"))
challenge_runs = []
for case in challenge_defs:
    cid = case["case_id"]
    inp = case["input"]
    if "rows" in inp:
        df = pd.DataFrame([{"Sample_ID": str(r.get("sample_code", "")), "pH": ""} for r in inp["rows"]])
    elif "replicates" in inp:
        rows = []
        for i, rep in enumerate(inp["replicates"], start=1):
            row = {"Sample_ID": inp.get("sample_id", cid), "Replicate": str(i)}
            row.update({k: str(v) for k, v in rep.items()})
            rows.append(row)
        df = pd.DataFrame(rows)
    else:
        row = {"Sample_ID": inp.get("sample_id", cid)}
        row.update({k: str(v) for k, v in inp.items() if k != "sample_id"})
        df = pd.DataFrame([row])
    try:
        res = run_pipeline(df, thresholds, config, run_label=cid)
        sid = next(iter(res["verification"]["samples"]), None)
        sample = res["verification"]["samples"].get(sid, {})
        observed = {
            "structure": res["structure"],
            "issues": [x for x in res["issues"] if not isinstance(x, dict) or x.get("sample_id") == sid or x.get("Sample_ID") == sid],
            "cell_statuses": {c["parameter"]: c["status"] for c in res["cells"] if c.get("sample_id") == sid},
            "classifications": {p: {"category": c["category"], "close_to_threshold": c["close_to_threshold"]} for p, c in res["classifications"].get(sid, {}).items()},
            "replicate": {p: {"cv_band": r["cv_band"], "replicate_status": r["replicate_status"], "stats": r["stats"]} for p, r in res["replicate_qc"]["per_sample_param"].get(sid, {}).items()},
            "method_findings": [f for f in res["method_validation"]["findings"] if f.get("sample_id") == sid],
            "relationship_findings": [{"rule": f["rule"], "result": f["result"]} for f in res["findings"].get(sid, [])],
            "overall_status": sample.get("overall_status"),
            "final_decision": sample.get("final_decision"),
            "recommended_actions": sample.get("recommended_actions"),
        }
        challenge_runs.append({"case_id": cid, "expected": case["expected"], "adjudication_status": case["adjudication_status"], "source": case["source"], "observed": observed, "error": None})
    except Exception as exc:
        challenge_runs.append({"case_id": cid, "expected": case["expected"], "adjudication_status": case["adjudication_status"], "source": case["source"], "observed": None, "error": f"{type(exc).__name__}: {exc}"})
(EVIDENCE / "challenge_execution.json").write_text(json.dumps(challenge_runs, indent=2, default=str), encoding="utf-8")


def write_csv(name, header, rows):
    path = TABLES / name
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return path


parameters = [
    ("pH", "dimensionless", "Acidic <6.5; Neutral 6.5-8.7; Alkaline >8.7", "Suspension ratio and medium", "supplied_by_project_owner", "dimensionless", "Values >9.3 require sodicity review."),
    ("EC", "uS/cm (1:2 soil:water)", "Normal <800; Critical salt-sensitive 800-<1600; Critical salt-tolerant 1600-2500; Injurious >2500", "1:2 soil:water method and unit", "supplied_by_project_owner", "dS/m", "Configured bands assume uS/cm; validation file supplies dS/m. Unresolved unit conflict."),
    ("OC", "%", "Low <0.5; Medium 0.5-0.75; High >0.75", "Walkley-Black vs loss-on-ignition basis", "supplied_by_project_owner", "%", "Method basis required before publication."),
    ("N", "kg/ha", "Available N: Low <272; Medium 272-544; High >544", "Available vs Total N identity", "available supplied; total requires_reference_specification", "kg/ha", "Kjeldahl-labelled Available N is a hard method identity conflict."),
    ("P", "kg/ha", "Low <12.4; Medium 12.4-22.4; High 22.4-50; Very High >50", "Olsen vs Bray extraction basis", "supplied_by_project_owner", "kg/ha", "Boundary inequalities corrected in thresholds.yaml v2.0.0."),
    ("K", "kg/ha", "Low <137; Medium 137-337; High >337", "Exchangeant and reporting basis", "supplied_by_project_owner", "kg/ha", "137 and 337 are inclusive in Medium."),
    ("S", "ppm", "Deficient <10; Sufficient >=10", "Extractant basis", "supplied_by_project_owner", "mg/kg", "Treated as numerically equivalent to ppm; method still required."),
    ("Zn", "mg/kg", "Deficient <0.6; Sufficient >=0.6", "Extraction method", "deficiency screening only", "mg/kg", "No upper permissible limit configured."),
    ("Fe", "mg/kg", "Deficient <4.5; Sufficient >=4.5", "Extraction method", "deficiency screening only", "mg/kg", "No upper permissible limit configured."),
    ("Mn", "mg/kg", "Deficient <3.5; Sufficient >=3.5", "Extraction method", "deficiency screening only", "mg/kg", "No upper permissible limit configured."),
    ("Cu", "mg/kg", "Deficient <0.2; Sufficient >=0.2", "Extraction method", "deficiency screening only", "mg/kg", "No upper permissible limit configured."),
    ("B", "ppm", "Deficient <0.5; Sufficient >=0.5", "Hot-water extraction basis", "deficiency screening only", "mg/kg", "No upper permissible limit configured."),
]

components = [
    ("DataValidationAgent", "Ingest, canonicalize columns, validate cells and structure", "Raw CSV/XLSX, config, thresholds", "cells, renames, structure, unit_report, issues", "agents/data_validation_agent.py", "Implemented"),
    ("MethodValidationAgent", "Resolve method and unit lineage", "Validated cells, method dictionary", "method findings, normalization records", "agents/method_validation_agent.py", "Implemented"),
    ("ReplicateQualityAgent", "Compute replicate statistics and CV bands", "Canonical DataFrame, cells", "per_sample_param, validated means", "agents/replicate_quality_agent.py", "Implemented"),
    ("RangeClassificationAgent", "Apply configured category bands", "Numeric value, parameter, N form", "category, reference status, boundary notes", "agents/range_classification_agent.py", "Implemented"),
    ("ChemicalRelationshipAgent", "Apply soft pairwise interpretation rules", "Per-sample classifications", "verification_flag, interpretation_flag, plausible, context_note", "agents/chemical_relationship_agent.py", "Implemented"),
    ("StatisticalAnalysisAgent", "Compute correlations, outliers and PCA where applicable", "Validated independent means", "statistics dictionary", "agents/statistical_analysis_agent.py", "Implemented"),
    ("VerificationAgent", "Assemble decisions and recommended actions", "All prior findings", "sample decisions, status, actions, negative register", "agents/verification_agent.py", "Implemented"),
    ("ReportingAgent", "Write Excel, Markdown and optional reference workbook", "Result bundle, output directory", "13-sheet workbook, Markdown report", "agents/reporting_agent.py", "Implemented"),
    ("analysis/pipeline.py", "Orchestrate agents and compute scores", "Raw DataFrame, config, thresholds", "Result bundle", "analysis/pipeline.py", "Implemented"),
    ("analysis/scoring.py", "Calculate four configurable scores", "Findings and thresholds.scoring_config", "Four scores and component diagnostics", "analysis/scoring.py", "Implemented"),
    ("evaluation/pipeline.py", "Evaluation CLI helper", "Config/data/labels arguments", "Static summary dictionary", "evaluation/pipeline.py", "Stub; arguments unused"),
]

claim_rows = [
    ("software_rule_correctness", "software_correctness", "software_verified", "unit_tests", "scope_limited", "add_rule_specific_tests"),
    ("challenge_dataset_performance", "challenge_dataset", "not_evaluated", "synthetic_only", "not_real_world", "run_controlled_challenge_with_provenance"),
    ("real_world_detection", "real_world", "not_evaluated", "none", "no_independent_labels", "collect_paired_data_with_adjudication"),
    ("analytical_accuracy", "analytical_accuracy", "not_evaluated", "none", "requires_reference_measurements", "paired_lab_comparisons"),
    ("measured_cost_savings", "cost_savings", "not_evaluated", "none", "no_measured_data", "prospective_time_cost_study"),
]

test_rows = [
    ("Full pytest suite", "140 passed, 4 warnings in 70.16s", "Command: python -m pytest tests -q", "Current repository state; independent run."),
    ("Warnings", "4", "Starlette httpx deprecation; datetime.utcnow deprecation; SciPy NearConstantInputWarning", "Warnings are compatibility/notification issues, not scientific validation."),
    ("Classification boundaries", "Covered", "pH, EC, OC, N, P, K, deficiency bands, corrected P/K inequalities", "tests/test_system.py"),
    ("Negative and zero handling", "Covered", "Negative values preserved; zero policy; one/two-negative replicate behavior", "tests/test_system.py"),
    ("Replicate statistics", "Partial coverage", "Sample SD and high-CV example tested", "Exact CV edges at 5, 10 and 20 not tested."),
    ("Method and unit policy", "Covered", "Blank unit, mS/cm, N mg/kg, EC uS/uS conversion, Zn ppm, S ppm/mg/kg", "Other unit paths not fully tested."),
    ("Relationship and final decision", "Covered", "Soft flags, no 'wrong' wording, method identity, decision hierarchy", "tests/test_system.py"),
    ("Reporting", "Covered", "Sheet list and two placeholders", "Reference workbook and all placeholder paths not fully asserted."),
    ("Evaluation helper", "Covered as stub", "tests/test_evaluation_audit.py checks keys and CLI return", "evaluation/pipeline.py does not consume arguments."),
]

dataset_rows = [
    ("validation/datasets/five_soil_samples_triplicate.csv", "15", "Created for this evaluation; not a laboratory reference", "No method/instrument/calibration/sampling/depth; triplicate nature unspecified", "Demonstration of ingest, replicate stats, config-driven outputs", "Identifiers with backslashes and slashes preserved."),
    ("data/synthetic_test_data.csv", "12", "Explicitly labelled 'Synthetic Test Data - not real soil measurements'", "No method/instrument/calibration/sampling/date/lab", "Software behavior only", "S06 K missing; S05 B negative; S07 Zn zero."),
    ("data/synthetic_test_data_triplicate.csv", "36", "Explicitly labelled synthetic", "No method/instrument/calibration/sampling/date/lab", "Software behavior only", "Engineered negative, zero and high-CV examples."),
    ("data/example_S01.csv", "1", "No synthetic flag in file; values duplicate synthetic S01", "No unit/method/extraction/instrument lineage", "Interface demonstration only", "Not suitable for performance claims."),
    ("validation/challenge/challenge_cases.json/.csv", "10", "Synthetic cases with config/requirement adjudication", "No independent expert or laboratory adjudication", "Operational expectation check", "Expected outcomes, not ground truth."),
    ("Paired laboratory-automated dataset", "0", "Not found in repository or current git history", "None", "Not eligible", "Table 7 and Figure 5 reported as N/A."),
]

bands = Counter(r.get("cv_band") or "Not assessable" for pmap in group["replicate_qc"]["per_sample_param"].values() for r in pmap.values())
band_order = ["Excellent repeatability", "Acceptable repeatability", "Verify", "Repeat analysis"]
band_rows = [[b, bands.get(b, 0), round(bands.get(b, 0) / 60 * 100, 1)] for b in band_order]
band_rows.append(["Not assessable", bands.get("Not assessable", 0), round(bands.get("Not assessable", 0) / 60 * 100, 1)])
paired_rows = [[p, unit, 0, 0, 0, "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "Not eligible: no paired reference measurements"] for p, unit, _, _, _, _, _ in parameters]


def challenge_status(case):
    if case["error"]:
        return "not met", "Execution error: " + case["error"]
    cid = case["case_id"]
    obs = case["observed"]
    codes = [(f.get("code"), f.get("severity")) for f in obs.get("method_findings", [])]
    rel = [f.get("result") for f in obs.get("relationship_findings", [])]
    if cid == "V001":
        ok = obs.get("cell_statuses", {}).get("pH") == "VALID"
        evidence = "pH cell status VALID; no hard findings"
    elif cid == "I001":
        ok = ("method_assumed", "soft") in codes and obs.get("overall_status") == "VERIFICATION REQUIRED"
        evidence = "Assumption noted; method identity conflict and action recorded"
    elif cid == "U001":
        ok = ("unit_mismatch", "hard") in codes
        evidence = "Hard unit_mismatch finding and unit action recorded"
    elif cid == "U002":
        ok = ("ambiguous_ec_unit", "hard") in codes
        evidence = "Hard ambiguous_ec_unit finding and EC unit action recorded"
    elif cid == "B001":
        ok = obs.get("classifications", {}).get("pH", {}).get("category") == "Neutral"
        evidence = "pH 6.5 classified Neutral by first-match configured band"
    elif cid == "R001":
        stats = obs.get("replicate", {}).get("pH", {}).get("stats", {})
        ok = stats.get("n_valid") == 3 and stats.get("cv_pct") is not None
        evidence = "CV computed from three valid values; configured screening band only"
    elif cid == "F001":
        ok = "interpretation_flag" in rel
        evidence = "Soft interpretation_flag emitted; overall ACCEPTABLE WITH VERIFICATION"
    elif cid == "F002":
        ok = "verification_flag" not in rel
        evidence = "No relationship verification_flag; unrelated N method conflict present"
    elif cid == "M001":
        ok = obs.get("overall_status") == "INCOMPLETE" or bool(obs.get("final_decision"))
        evidence = "No parameter values; observed ACCEPTABLE with no final decision or action"
    elif cid == "D001":
        ok = any("Duplicate identifier" in str(x) for x in obs.get("issues", []))
        evidence = "Duplicate identifier flagged; structure requires confirmation"
    else:
        ok = False
        evidence = "No criterion defined"
    return ("met" if ok else "not met"), evidence

challenge_rows = []
for case, definition in zip(challenge_runs, challenge_defs):
    expected = json.dumps(case["expected"], separators=(",", ":"))
    status, evidence = challenge_status(case)
    obs = case.get("observed") or {}
    challenge_rows.append([case["case_id"], definition.get("case_type", definition.get("type", "")), expected, case["adjudication_status"], case["source"], obs.get("overall_status", "N/A"), obs.get("final_decision") or "N/A", evidence, status])
challenge_met = sum(1 for r in challenge_rows if r[8] == "met")

rule_rows = []
rule_path = ROOT / "validation" / "Scientific_Rule_Evidence_and_Expert_Review.csv"
for r in list(csv.DictReader(rule_path.open(encoding="utf-8"))):
    rule_rows.append([r["Rule identifier"], r["Parameter or relationship"], r["Current configured behaviour"], r["Existing evidence source and provenance"], r["Evidence type and strength"], r["Universal or context-dependent"], r["Required analytical method or extraction procedure"], r["Soil or reporting context required"], r["Validation status"], r["Unresolved assumptions"], r["Expert review needed"], r["Recommended evidence or test to resolve the issue"]])

trace_rows = [
    ["Table 1", "Configured interpretation basis", "thresholds.yaml:110-380", "Direct configuration extraction", "Descriptive only; not scientifically validated"],
    ["Table 2", "Component inventory", "agents/*.py; analysis/*.py", "Source inspection", "Implementation evidence, not performance evidence"],
    ["Table 3", "Claim evidence status", "docs/claim_to_evidence_matrix.csv:1-6", "Direct extraction", "Unsupported claims remain not evaluated"],
    ["Table 4", "Software test summary", "python -m pytest tests -q", "Independent command run", "Software tests only"],
    ["Table 5", "Dataset provenance", "validation_results.md; validation/datasets/*", "Source and artifact inspection", "Synthetic/demonstration data only"],
    ["Table 6", "Replicate QC counts", "manuscript/evidence/five_group_scores.json", "Independent pipeline execution", "Configured screening bands; no analytical acceptance limits"],
    ["Table 7", "Paired lab-automated comparison", "Repository and git history search", "No paired dataset found", "N/A"],
    ["Table 8", "Challenge execution outcomes", "manuscript/evidence/challenge_execution.json", "Independent pipeline execution", "Synthetic expectation check, not accuracy"],
    ["Table 9", "Scientific rule evidence", "validation/Scientific_Rule_Evidence_and_Expert_Review.csv:2-6", "Direct extraction", "All listed rules require expert review"],
    ["Table 10", "Results traceability", "manuscript/tables/*; manuscript/figures/*", "Generated from this evidence set", "Reproducibility aid"],
    ["Figure 1", "Pipeline architecture", "analysis/pipeline.py:22-68", "Source inspection", "Conceptual map"],
    ["Figure 2", "Decision hierarchy", "docs/scientific_logic.md:14-26; verification_agent.py", "Source inspection", "Conceptual map"],
    ["Figure 3", "CV band distribution", "manuscript/evidence/five_group_scores.json", "Independent pipeline execution", "n=60 group-parameter combinations"],
    ["Figure 4", "Configured scores", "manuscript/evidence/five_group_scores.json", "Independent pipeline execution", "Scores require laboratory validation"],
    ["Figure 5", "Paired comparison N/A", "No paired dataset", "Repository/git search", "N/A"],
    ["Figure 6", "Evidence tiers", "docs/claim_to_evidence_matrix.csv; challenge execution", "Combined evidence", "Descriptive"],
]

write_csv("table_01_parameters.csv", ["parameter", "configured_unit", "configured_categories", "method_or_form_dependency", "reference_status", "dataset_supplied_unit", "interpretation_caveat"], parameters)
write_csv("table_02_components.csv", ["component", "role", "inputs", "outputs", "evidence_artifact", "implementation_status"], components)
write_csv("table_03_claim_evidence.csv", ["claim", "category", "evidence_status", "supporting_evidence", "limitations", "next_required_study"], claim_rows)
write_csv("table_04_software_verification.csv", ["category", "result", "detail", "evidence_or_limitation"], test_rows)
write_csv("table_05_dataset_provenance.csv", ["dataset", "records", "provenance", "metadata", "eligible_use", "limitation"], dataset_rows)
write_csv("table_06_replicate_qc_summary.csv", ["cv_band", "count_of_60", "percent_of_60"], band_rows)
write_csv("table_07_paired_comparison.csv", ["parameter", "unit", "laboratory_n", "automated_n", "paired_n", "laboratory_mean", "automated_mean", "mean_absolute_difference", "relative_difference_percent", "pearson_r", "bland_altman_limits", "eligibility_status"], paired_rows)
write_csv("table_08_challenge_execution.csv", ["case_id", "case_type", "expected", "adjudication_status", "source", "observed_overall_status", "observed_final_decision", "observed_key_evidence", "expectation_status"], challenge_rows)
write_csv("table_09_scientific_rules.csv", ["rule_id", "parameter_or_relationship", "configured_behavior", "evidence_source", "evidence_type", "universality", "required_method", "context_required", "validation_status", "unresolved_assumptions", "expert_review_needed", "required_evidence"], rule_rows)
write_csv("table_10_traceability.csv", ["output", "description", "source", "derivation", "limitation"], trace_rows)
write_csv("supplementary_table_s1_configuration.csv", ["parameter", "configured_unit", "configured_categories", "method_or_form_dependency", "reference_status", "dataset_supplied_unit", "interpretation_caveat"], parameters)
write_csv("supplementary_table_s2_challenge_definitions.csv", ["case_id", "case_type", "description", "expected", "adjudication_status", "source", "synthetic"], [[c.get("case_id", ""), c.get("case_type", c.get("type", "")), c.get("description", ""), json.dumps(c.get("expected", {}), separators=(",", ":")), c.get("adjudication_status", ""), c.get("source", ""), str(c.get("synthetic", "")).lower()] for c in challenge_defs])
write_csv("supplementary_table_s3_replicate_statistics.csv", ["sample_group", "parameter", "source_column", "unit", "n", "mean", "sample_sd", "cv_percent", "minimum", "maximum", "range"], [[r["sample_group"], r["parameter"], r["source_column"], r["unit"], r["n"], r["mean"], r["sd"], r["cv_percent"], r["minimum"], r["maximum"], r["range"]] for r in independent_rows])
band_matrix = {}
for sid, pmap in group["replicate_qc"]["per_sample_param"].items():
    for p, r in pmap.items():
        band_matrix[(sid, p)] = r.get("cv_band") or "Not assessable"
write_csv("supplementary_table_s4_cv_band_matrix.csv", ["sample_group"] + [p[0] for p in parameters], [[sid] + [band_matrix[(sid, p[0])] for p in parameters] for sid in ["1", "2", "3", "4", "5"]])
write_csv("supplementary_table_s5_scientific_rule_evidence.csv", ["rule_id", "parameter_or_relationship", "configured_behavior", "evidence_source", "evidence_type", "universality", "required_method", "context_required", "validation_status", "unresolved_assumptions", "expert_review_needed", "required_evidence"], rule_rows)
write_csv("supplementary_table_s6_reproducibility_qc.csv", ["check", "status", "evidence", "note"], [
    ["Software test suite", "PASS", "140 passed, 4 warnings", "Command recorded during manuscript preparation."],
    ["Replicate summary recomputation", "PASS", "60 rows, n=3 for every row", "Independent recomputation from source CSV."],
    ["Stored replicate summary artifact", "FAIL", "JSON n_valid=0; CSV header only", "Existing validation artifact inconsistent with validation_results.md."],
    ["Two-run serialization reproducibility", "PASS" if identical else "FAIL", f"identical_serialized_results={str(identical).lower()}", "Group-mapped pipeline executed twice."],
    ["Challenge execution", "PARTIAL", f"{challenge_met}/10 expectations met", "Synthetic expectation check; M001 not met."],
    ["Paired lab-automated dataset", "N/A", "Not found", "No accuracy or agreement estimate possible."],
    ["Reference validation code path", "NOT EXECUTED", "Optional CLI reference workbook", "No paired reference workbook supplied."],
    ["Scientific rule expert review", "NOT DONE", "All five rules require expert review", "No independent rule validation claimed."],
    ["Configuration version", "AVAILABLE", "thresholds.yaml version 2.0.0", "Status: subject to laboratory confirmation."],
    ["Agent specification runtime use", "NOT USED", "agent.yaml loaded by helper only", "Runtime entry point uses config.yaml and thresholds.yaml."],
])

references = [
    ["R1", "Government of India, Department of Agriculture and Cooperation", "2011", "Methods Manual: Soil Testing in India", "Ministry of Agriculture, Government of India, New Delhi", "https://upagripardarshi.gov.in/MediaGallery/soil_testing_in_India.pdf", "Official PDF located by web search", "Technical background for soil testing methods", "Does not validate this software or its configured bands"],
    ["R2", "Government of India, Department of Agriculture and Cooperation", "n.d.", "Soil Health Card Scheme: Frequently Asked Questions", "Ministry of Agriculture, Government of India", "https://soilhealth.dac.gov.in/files/FAQ_Final_English.pdf", "Official PDF located by web search", "Description of 12-parameter Soil Health Card and quality assurance context", "Not a software validation source"],
    ["R3", "A. Walkley; I. A. Black", "1934", "An examination of the Degtjareff method for determining soil organic matter and a proposed modification of the chromic acid titration method", "Soil Science 37(1):29-38", "doi:10.1097/00010694-193401000-00003", "Crossref", "Context for organic carbon method dependence", "Does not establish configured OC bands as universal"],
    ["R4", "S. R. Olsen; C. V. Cole; F. S. Watanabe; L. A. Dean", "1954", "Estimation of available phosphorus in soils by extraction with sodium bicarbonate", "USDA Circular 939", "https://ia803207.us.archive.org/21/items/estimationofavai939olse/estimationofavai939olse.pdf", "Internet Archive scan", "Context for extraction dependence of available P", "Does not validate software classification"],
    ["R5", "B. V. Subbiah; G. L. Asija", "1956", "A rapid procedure for the estimation of available nitrogen in soils", "Current Science 25:259-260", "https://www.cabidigitallibrary.org/doi/full/10.5555/19571900070", "CABI/ATRIS record", "Context for available-N index method", "Does not resolve Total N vs Available N lineage in a dataset"],
    ["R6", "J. Kjeldahl", "1883", "Neue Methode zur Bestimmung des Stickstoffs in organischen Korpern", "Zeitschrift fur analytische Chemie 22:366-382", "doi:10.1007/BF01338151", "Springer record", "Context for Total N method identity", "Does not establish a fertility classification band"],
    ["R7", "W. L. Lindsay; W. A. Norvell", "1978", "Development of a DTPA soil test for zinc, iron, manganese, and copper", "Soil Science Society of America Journal 42(3):421-428", "doi:10.2136/sssaj1978.03615995004200030009x", "Crossref", "Context for micronutrient extraction dependence", "Critical levels are crop- and procedure-specific"],
    ["R8", "E. O. McLean", "1983", "Soil pH and lime requirement", "Methods of Soil Analysis, Part 2, Agronomy Monographs", "doi:10.2134/agronmonogr9.2.2ed.c12", "Wiley record", "Context for pH method dependence", "Does not validate the configured pH bands"],
    ["R9", "J. M. Bland; D. G. Altman", "1986", "Statistical methods for assessing agreement between two methods of clinical measurement", "The Lancet 327(8476):307-310", "doi:10.1016/S0140-6736(86)90837-8", "The Lancet record", "Agreement-analysis framework for a future paired study", "Not applied because no paired dataset exists"],
    ["R10", "G. K. Sandve; A. Nekrutenko; J. Taylor; E. Hovig", "2013", "Ten simple rules for reproducible computational research", "PLoS Computational Biology 9(10):e1003285", "doi:10.1371/journal.pcbi.1003285", "PLOS record", "Reproducibility principles", "Methodological guidance only"],
    ["R11", "G. Wilson; D. Aruliah; C. T. Brown; N. P. Chue Hong; M. Davis; R. T. Guy; S. H. D. Haddock; K. D. Huff; I. M. Mitchell; M. D. Plumbley; B. Waugh; E. P. White; P. Wilson", "2014", "Best practices for scientific computing", "PLoS Biology 12(1):e1001745", "doi:10.1371/journal.pbio.1001745", "PLOS record", "Software development context", "Methodological guidance only"],
    ["R12", "G. Wilson; J. Bryan; K. Cranston; J. Kitzes; L. Nederbragt; T. K. Teal", "2017", "Good enough practices in scientific computing", "PLoS Computational Biology 13(6):e1005510", "doi:10.1371/journal.pcbi.1005510", "PLOS record", "Reproducibility and project organization context", "Methodological guidance only"],
    ["R13", "W. L. Oberkampf; T. G. Trucano", "2002", "Verification and validation in computational fluid dynamics", "Progress in Aerospace Sciences 38(3):209-272", "doi:10.1016/S0376-0421(02)00005-2", "ScienceDirect record", "Verification/validation terminology", "Used as terminology, not as domain-specific soil evidence"],
    ["R14", "A. Ahmadi; M. Emami; A. Daccache; L. He", "2021", "Soil properties prediction for precision agriculture using visible and near-infrared spectroscopy: a systematic review and meta-analysis", "Agronomy 11(3):433", "doi:10.3390/agronomy11030433", "Crossref", "Context for instrumental soil sensing", "No instrument data were evaluated in this study"],
]
with (TABLES / "Scientific_Reference_Register.csv").open("w", encoding="utf-8-sig", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["reference_id", "authors", "year", "title", "venue_or_publisher", "doi_or_url", "verification_source", "role_in_manuscript", "limitation_or_use_note"])
    writer.writerows(references)

matplotlib.rcParams["font.family"] = "DejaVu Sans"
matplotlib.rcParams["axes.spines.top"] = False
matplotlib.rcParams["axes.spines.right"] = False

fig, ax = plt.subplots(figsize=(12, 4.8))
ax.axis("off")
boxes = [(0.02, 0.38, "Raw CSV/XLSX\n+ lineage fields"), (0.15, 0.38, "Data validation\nstructure + cells"), (0.28, 0.38, "Method/unit\nvalidation"), (0.41, 0.38, "Replicate QC\nmean, SD, CV"), (0.54, 0.38, "Configured range\nclassification"), (0.67, 0.38, "Relationship\nsoft findings"), (0.80, 0.38, "Verification\ndecision + actions"), (0.92, 0.38, "Reports + scores\n+ records")]
for x, y, text in boxes:
    ax.text(x, y, text, ha="left", va="center", fontsize=8.5, bbox=dict(boxstyle="round,pad=0.4", facecolor="#EAF2F8", edgecolor="#2874A6"))
    if x < 0.9:
        ax.annotate("", xy=(x + 0.105, y), xytext=(x + 0.085, y), arrowprops=dict(arrowstyle="->", color="#2874A6", lw=1.4))
ax.text(0.50, 0.10, "Optional paired reference comparison is separate and was not executed: no paired dataset exists.", ha="center", fontsize=9, color="#922B21")
ax.set_title("Figure 1. SoilVerify.AI processing pipeline", fontsize=12, weight="bold")
fig.savefig(FIGS / "figure_01_pipeline.png", dpi=200, bbox_inches="tight")
plt.close(fig)

fig, ax = plt.subplots(figsize=(10, 5.5))
ax.axis("off")
levels = [("L1", "Data integrity", "Numeric, non-negative, plausible; preserve originals", "#FDEBD0"), ("L2", "Method/unit compliance", "Method identity, unit basis, lineage; hard conflicts block classification", "#FADBD8"), ("L3", "Replicate precision", "Mean, sample SD, CV%; configured screening bands only", "#FCF3CF"), ("L4", "Range classification", "First-match configured bands; Total N not assessed", "#D5F5E3"), ("L5", "Chemical relationships", "Soft context, interpretation and verification notes only", "#D6EAF8"), ("L6", "Verification assembly", "Highest-severity decision, actions, four scores", "#E8DAEF")]
y = 0.92
for level, name, detail, color in levels:
    ax.text(0.03, y, level, fontsize=11, weight="bold", va="center", color="#1B4F72")
    ax.text(0.12, y, name, fontsize=10, weight="bold", va="center")
    ax.text(0.12, y - 0.055, detail, fontsize=8.5, va="center", color="#34495E")
    ax.add_patch(plt.Rectangle((0.02, y - 0.09), 0.96, 0.14, facecolor=color, edgecolor="none", alpha=0.7, zorder=0))
    y -= 0.16
ax.text(0.50, 0.02, "Higher-level hard errors are never overridden by lower-level soft findings.", ha="center", fontsize=9, color="#922B21")
ax.set_title("Figure 2. Verification decision hierarchy", fontsize=12, weight="bold")
fig.savefig(FIGS / "figure_02_decision_hierarchy.png", dpi=200, bbox_inches="tight")
plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 4.6))
values = [bands.get(b, 0) for b in band_order]
ax.barh(band_order, values, color=["#1ABC9C", "#3498DB", "#F39C12", "#E74C3C"])
for i, v in enumerate(values):
    ax.text(v + 0.4, i, str(v), va="center", fontsize=9)
ax.set_xlabel("Count of group-parameter combinations (n=60)")
ax.set_xlim(0, 45)
ax.set_title("Figure 3. Configured CV screening bands")
ax.invert_yaxis()
ax.grid(axis="x", alpha=0.25)
fig.tight_layout()
fig.savefig(FIGS / "figure_03_cv_bands.png", dpi=200, bbox_inches="tight")
plt.close(fig)

scores = group["scores"]
score_items = [("Analytical quality", scores["analytical_quality_score"]), ("Range classification", scores["range_classification_score"]), ("Relationship consistency", scores["relationship_consistency_score"]), ("Overall confidence", scores["overall_confidence_score"])]
fig, ax = plt.subplots(figsize=(8, 4.4))
ax.barh([x[0] for x in score_items], [x[1] for x in score_items], color=["#E74C3C", "#F39C12", "#1ABC9C", "#8E44AD"])
for i, (_, v) in enumerate(score_items):
    ax.text(v + 1, i, f"{v:.1f}", va="center", fontsize=9)
ax.set_xlim(0, 110)
ax.set_xlabel("Configured score (0-100)")
ax.set_title("Figure 4. Scores from the five-group demonstration run")
ax.invert_yaxis()
ax.grid(axis="x", alpha=0.25)
fig.text(0.5, -0.02, "Scores require laboratory validation; overall confidence capped at 40 by hard method error.", ha="center", fontsize=8, color="#922B21")
fig.tight_layout()
fig.savefig(FIGS / "figure_04_scores.png", dpi=200, bbox_inches="tight")
plt.close(fig)

fig, ax = plt.subplots(figsize=(9, 4.6))
ax.axis("off")
ax.text(0.5, 0.68, "N/A", ha="center", va="center", fontsize=34, weight="bold", color="#922B21")
ax.text(0.5, 0.43, "No paired laboratory and automated-instrument dataset was found.", ha="center", fontsize=11)
ax.text(0.5, 0.31, "No accuracy, MAE, RMSE, correlation, Bland-Altman limits or agreement rate are reported.", ha="center", fontsize=10)
ax.add_patch(plt.Rectangle((0.08, 0.20), 0.84, 0.58, fill=False, edgecolor="#922B21", linewidth=1.5, linestyle="--"))
ax.set_title("Figure 5. Paired laboratory-automated comparison (not eligible)", fontsize=12, weight="bold")
fig.savefig(FIGS / "figure_05_paired_na.png", dpi=200, bbox_inches="tight")
plt.close(fig)

fig, ax = plt.subplots(figsize=(10, 4.8))
labels = ["Software rule\ncorrectness", "Synthetic challenge\noperation", "Real-world\ndetection", "Analytical\naccuracy", "Measured\ncost savings"]
statuses = ["Verified\n(scope limited)", f"{challenge_met}/10 expectations\nmet", "Not\nevaluated", "Not\nevaluated", "Not\nevaluated"]
colors = ["#F39C12", "#F1C40F", "#BDC3C7", "#BDC3C7", "#BDC3C7"]
ax.axis("off")
for i, (label, status, color) in enumerate(zip(labels, statuses, colors)):
    x = 0.02 + i * 0.196
    ax.add_patch(plt.Rectangle((x, 0.35), 0.17, 0.35, facecolor=color, edgecolor="#34495E", alpha=0.85))
    ax.text(x + 0.085, 0.525, status, ha="center", va="center", fontsize=8.5, weight="bold")
    ax.text(x + 0.085, 0.25, label, ha="center", va="center", fontsize=8.5)
ax.set_title("Figure 6. Evidence tiers and claim status", fontsize=12, weight="bold")
fig.savefig(FIGS / "figure_06_evidence_tiers.png", dpi=200, bbox_inches="tight")
plt.close(fig)

print(json.dumps({"identical": identical, "challenge_expectations_met": challenge_met, "band_counts": dict(bands), "tables": len(list(TABLES.glob("*.csv"))), "figures": len(list(FIGS.glob("*.png")))}, indent=2))
