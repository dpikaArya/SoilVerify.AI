"""System tests for the Soil Health Card Parameter Verification Agent.

Covers the 34 mandated cases plus the cross-cutting guarantees: raw value
preservation, mean-based correlations, single-sample guards, negative value
handling, corrected P/K inequalities and the separation between fertility
classification, analytical plausibility, replicate precision, internal
consistency and analytical accuracy.
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.config_loader import PARAM_ORDER, load_config, load_thresholds
from analysis.pipeline import run_pipeline
from agents.range_classification_agent import RangeClassificationAgent

THRESHOLDS = load_thresholds(ROOT)
CONFIG = load_config(ROOT)

NORMAL = {"pH": 7.2, "EC": 310, "OC": 0.62, "N": 410, "P": 18.5, "K": 240,
          "S": 12.3, "Zn": 0.7, "Fe": 5.0, "Mn": 4.0, "Cu": 0.25, "B": 0.6}


def make_df(rows):
    """rows: list of dicts with Sample_ID (+ optional Replicate) and params."""
    has_replicate = any("Replicate" in r for r in rows)
    columns = ["Sample_ID"] + (["Replicate"] if has_replicate else []) + PARAM_ORDER
    data = []
    for r in rows:
        base = {c: None for c in columns}
        for key, val in r.items():
            col = key if key in columns else (
                "Sample_ID" if key.lower() == "sample_id" else
                "Replicate" if key.lower() == "replicate" else key)
            base[col] = val
        data.append(base)
    return pd.DataFrame(data, columns=columns)


def sample_row(sample_id="S01", **overrides):
    row = {"Sample_ID": sample_id}
    row.update({k: v for k, v in NORMAL.items()})
    row.update(overrides)
    return row


def run(df, label="test"):
    return run_pipeline(df.copy(), THRESHOLDS, CONFIG, run_label=label)


def assessment(result, sid, param):
    for a in result["verification"]["samples"][sid]["assessments"]:
        if a["Parameter"] == param:
            return a
    raise KeyError(param)


def category(result, sid, param):
    rec = result["classifications"][sid][param]
    return rec["category"]


def triplicate_rows(sid, values_by_param):
    rows = []
    for rep in ("R1", "R2", "R3"):
        row = {"Sample_ID": sid, "Replicate": rep}
        for param, vals in values_by_param.items():
            row[param] = vals[("R1", "R2", "R3").index(rep)]
        for param in PARAM_ORDER:
            row.setdefault(param, NORMAL[param])
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# 1-11. Classification behaviour (single samples)
# ---------------------------------------------------------------------------
class TestClassification:
    def test_01_normal_single_sample(self):
        df = make_df([sample_row()])
        res = run(df)
        s = res["verification"]["samples"]["S01"]
        assert s["overall_status"] == "ACCEPTABLE"
        assert s["counts"]["acceptable"] == len(PARAM_ORDER)
        assert res["structure"]["type"] == "single_sample_single_measurement"

    def test_02_acidic_sample(self):
        res = run(make_df([sample_row(pH=5.4)]))
        assert category(res, "S01", "pH") == "Acidic"

    def test_03_normal_ph_sample(self):
        res = run(make_df([sample_row(pH=6.9)]))
        assert category(res, "S01", "pH") == "Normal"

    def test_04_alkaline_sample(self):
        res = run(make_df([{"Sample_ID": "S01", "pH": 8.82, "EC": 191,
                            "OC": 1.5825, "N": 571, "P": 80.67, "K": 416,
                            "S": 10.1, "Zn": 14.199, "Fe": 10.57,
                            "Mn": 46.16, "Cu": 6, "B": 0.138}]))
        assert category(res, "S01", "pH") == "Alkaline"
        assert res["structure"]["type"] == "single_sample_single_measurement"

    def test_05_sodic_sample(self):
        res = run(make_df([sample_row(pH=9.6, EC=2800)]))
        assert category(res, "S01", "pH") == "Alkali, Sodic"

    def test_06_ec_normal(self):
        res = run(make_df([sample_row(EC=191)]))
        assert category(res, "S01", "EC") == "Normal"

    def test_07_high_ec_bands(self):
        agent = RangeClassificationAgent(THRESHOLDS, CONFIG)
        assert agent.classify("EC", 799)["category"] == "Normal"
        assert agent.classify("EC", 800)["category"] == \
            "Critical for salt sensitive crops"
        assert agent.classify("EC", 1600)["category"] == \
            "Critical for salt tolerant crops"
        assert agent.classify("EC", 2500)["category"] == \
            "Critical for salt tolerant crops"
        assert agent.classify("EC", 2800)["category"] == "Injurious to all crops"

    def test_08_high_oc(self):
        res = run(make_df([sample_row(OC=1.5825)]))
        assert category(res, "S01", "OC") == "High"

    def test_09_low_n(self):
        res = run(make_df([sample_row(N=200)]))
        assert category(res, "S01", "N") == "Low"

    def test_10_p_inequality_corrections(self):
        """Corrected inequalities: >12.4=Low and <50=Very High are forbidden."""
        agent = RangeClassificationAgent(THRESHOLDS, CONFIG)
        assert agent.classify("P", 12.39)["category"] == "Low"
        assert agent.classify("P", 12.4)["category"] == "Medium"
        assert agent.classify("P", 22.4)["category"] == "Medium"
        assert agent.classify("P", 22.41)["category"] == "High"
        assert agent.classify("P", 50)["category"] == "High"
        assert agent.classify("P", 50.1)["category"] == "Very High"

    def test_10b_k_boundaries(self):
        agent = RangeClassificationAgent(THRESHOLDS, CONFIG)
        assert agent.classify("K", 136.9)["category"] == "Low"
        assert agent.classify("K", 137)["category"] == "Medium"
        assert agent.classify("K", 337)["category"] == "Medium"
        assert agent.classify("K", 337.1)["category"] == "High"

    def test_11_high_k(self):
        res = run(make_df([sample_row(K=416)]))
        assert category(res, "S01", "K") == "High"


# ---------------------------------------------------------------------------
# 12-17. Deficiency classification per parameter
# ---------------------------------------------------------------------------
class TestDeficiencies:
    @pytest.mark.parametrize("param,value", [
        ("S", 9.5), ("Zn", 0.45), ("Cu", 0.15), ("Fe", 3.8),
        ("Mn", 2.5), ("B", 0.138)])
    def test_deficient_categories(self, param, value):
        res = run(make_df([sample_row(**{param: value})]))
        assert category(res, "S01", param) == "Deficient"
        row = assessment(res, "S01", param)
        assert row["Category"] == "Deficient"
        assert row["Acceptable"].startswith("Yes")

    def test_s_boundary_sufficient(self):
        agent = RangeClassificationAgent(THRESHOLDS, CONFIG)
        assert agent.classify("S", 10.0)["category"] == "Sufficient"
        assert agent.classify("B", 0.5)["category"] == "Sufficient"
        assert agent.classify("Zn", 0.6)["category"] == "Sufficient"


# ---------------------------------------------------------------------------
# 18-21. Negative values (all preserved, never converted)
# ---------------------------------------------------------------------------
class TestNegativeValues:
    @pytest.mark.parametrize("param,value", [
        ("pH", -6.5), ("EC", -50), ("OC", -0.3), ("B", -0.12)])
    def test_negative_single_values(self, param, value):
        df = make_df([sample_row(**{param: value})])
        res = run(df)
        row = assessment(res, "S01", param)
        assert row["Category"] == "Not assessed"
        assert row["Acceptable"] == "No - Verify"
        assert "Invalid negative value" in row["Internal Consistency Assessment"]
        cell = next(c for c in res["cells"]
                    if c["parameter"] == param and c["sample_id"] == "S01")
        assert cell["status"] == "NEGATIVE"
        assert cell["raw_value"] == value
        assert res["verification"]["samples"]["S01"]["overall_status"] == \
            "VERIFICATION REQUIRED"
        neg_register = res["verification"]["negative_reports"]
        assert any(n["Parameter"] == param and n["Original Value"] == value
                   for n in neg_register)
        assert res["raw_df"].loc[0, param] == value

    def test_negative_b_report_fields(self):
        df = make_df([sample_row(B=-0.12)])
        res = run(df)
        n = next(n for n in res["verification"]["negative_reports"]
                 if n["Parameter"] == "B")
        assert n["Original Value"] == -0.12
        assert "Invalid negative value" in n["Negative Value Status"]
        assert "outside the expected analytical domain" in n["Reason"]
        assert "calibration" in n["Recommended Action"]

    def test_negative_not_converted_to_zero(self):
        df = make_df([sample_row(B=-0.12)])
        res = run(df)
        assert res["replicate_qc"]["validated_means_df"].loc["S01", "B"] is None or \
            pd.isna(res["replicate_qc"]["validated_means_df"].loc["S01", "B"])
        means_sheet_val = assessment(res, "S01", "B")["Value Used"]
        assert means_sheet_val is None

    def test_small_negative_noise_tolerance_wording(self):
        th = copy.deepcopy(THRESHOLDS)
        th["analytical_noise_tolerance"]["Zn"] = 0.05
        from agents.data_validation_agent import DataValidationAgent

        df = make_df([sample_row(Zn=-0.03)])
        cells = DataValidationAgent(th, CONFIG).run(df)["cells"]
        zn_cell = next(c for c in cells if c["parameter"] == "Zn")
        assert zn_cell["status"] == "NEGATIVE"
        assert "negative_within_noise_tolerance" in zn_cell["flags"]
        assert any("Possible analytical noise" in note
                   for note in zn_cell["notes"])
        assert zn_cell["raw_value"] == -0.03


# ---------------------------------------------------------------------------
# 22-23. Triplicate negative handling
# ---------------------------------------------------------------------------
class TestTriplicateNegatives:
    def test_one_negative_replicate(self):
        df = make_df(triplicate_rows("T04", {"B": [0.14, -0.03, 0.15]}))
        res = run(df)
        rec = res["replicate_qc"]["per_sample_param"]["T04"]["B"]
        assert rec["n_negative"] == 1
        assert rec["replicate_status"] == "Verification Required"
        assert rec["validated_mean"] is None
        statuses = dict(zip(rec["labels"], rec["statuses"]))
        assert statuses["R1"] == "VALID"
        assert statuses["R2"] == "NEGATIVE"
        assert statuses["R3"] == "VALID"
        row = assessment(res, "T04", "B")
        assert row["Category"] == "Not assessed"
        assert row["Value Used"] is None

    def test_two_negative_replicates(self):
        df = make_df(triplicate_rows("T05", {"Zn": [-0.02, 0.55, -0.04]}))
        res = run(df)
        rec = res["replicate_qc"]["per_sample_param"]["T05"]["Zn"]
        assert rec["n_negative"] == 2
        assert rec["replicate_status"] == "Critical Verification Required"
        assert res["verification"]["samples"]["T05"]["overall_status"] == \
            "VERIFICATION REQUIRED"


# ---------------------------------------------------------------------------
# 24-27. Missing / zero / CV behaviour
# ---------------------------------------------------------------------------
class TestMissingZeroCV:
    def test_missing_value(self):
        df = make_df([sample_row(K=None)])
        res = run(df)
        row = assessment(res, "S01", "K")
        assert row["Category"] == "Missing"
        assert row["Acceptable"] == "Verify"
        s = res["verification"]["samples"]["S01"]
        assert s["overall_status"] == "INCOMPLETE"
        assert s["counts"]["missing"] == 1

    def test_zero_triplicate_no_division_error(self):
        df = make_df(triplicate_rows("T06", {"P": [0, 0, 0]}))
        res = run(df)
        rec = res["replicate_qc"]["per_sample_param"]["T06"]["P"]
        assert rec["stats"]["mean"] == 0
        assert rec["stats"]["sd"] == 0
        assert rec["stats"]["cv_pct"] is None
        assert rec["stats"]["cv_note"] == "Not interpretable because mean = 0."
        assert rec["validated_mean"] == 0
        assert category(res, "T06", "P") == "Low"

    def test_high_cv_repeat_analysis(self):
        df = make_df(triplicate_rows("T03", {"N": [210, 340, 260]}))
        res = run(df)
        rec = res["replicate_qc"]["per_sample_param"]["T03"]["N"]
        stats = rec["stats"]
        assert stats["mean"] == pytest.approx(810 / 3)
        expected_sd = ((210 - 270) ** 2 + (340 - 270) ** 2 + (260 - 270) ** 2) / 2
        assert stats["sd"] == pytest.approx(expected_sd ** 0.5)
        assert stats["cv_pct"] == pytest.approx(stats["sd"] / stats["mean"] * 100)
        assert rec["cv_band"] == "Repeat analysis"
        assert res["verification"]["samples"]["T03"]["overall_status"] == \
            "VERIFICATION REQUIRED"

    def test_low_cv_excellent(self):
        df = make_df(triplicate_rows("T01", {
            "pH": [7.3, 7.3, 7.4], "N": [415, 417, 416]}))
        res = run(df)
        rec = res["replicate_qc"]["per_sample_param"]["T01"]["N"]
        assert rec["cv_band"] == "Excellent repeatability"
        assert rec["validated_mean"] == pytest.approx(416.0)


# ---------------------------------------------------------------------------
# 28-32. Dataset structure modes
# ---------------------------------------------------------------------------
class TestDatasetStructures:
    def test_single_sample_without_replicates(self):
        df = make_df([sample_row()])
        res = run(df)
        stats = res["statistics"]
        assert stats["applicable"] is False
        assert "independent" in stats["reason"]

    def test_single_sample_with_triplicates_message(self):
        df = make_df(triplicate_rows("S01", {}))
        res = run(df)
        assert res["structure"]["type"] == "single_sample_with_replicates"
        recs = res["replicate_qc"]["per_sample_param"]["S01"]
        assert all(r["cv_band"] is not None or r["stats"]["mean"] is not None
                   for r in recs.values())
        assert res["statistics"]["applicable"] is False
        reporter_note = res["statistics"].get("reason", "")
        assert "independent" in reporter_note

    def test_multiple_samples_without_replicates_correlations(self):
        df = pd.read_csv(ROOT / "data" / "synthetic_test_data.csv")
        res = run(df.drop(columns=["Dataset_Note"]))
        stats = res["statistics"]
        assert stats["applicable"] is True
        assert stats["pearson"], "expected pearson rows"
        assert stats["spearman"], "expected spearman rows"
        pair = next(r for r in stats["pearson"]
                    if {r["parameter_1"], r["parameter_2"]} == {"pH", "Fe"})
        assert pair["n_pairs"] <= 12
        outlier_k = [o for o in stats["outliers"]
                     if o["sample_id"] == "S08" and o["parameter"] == "K"]
        assert outlier_k, "S08 K=1450 must be flagged as an outlier"
        assert res["raw_df"].loc[res["raw_df"]["Sample_ID"] == "S08",
                                 "K"].iloc[0] == 1450

    def test_multiple_samples_with_triplicates_use_means(self):
        df = pd.read_csv(ROOT / "data" / "synthetic_test_data_triplicate.csv")
        res = run(df.drop(columns=["Dataset_Note"]))
        stats = res["statistics"]
        assert stats["applicable"] is True
        pair = next(r for r in stats["pearson"]
                    if {r["parameter_1"], r["parameter_2"]} == {"pH", "OC"})
        assert pair["n_pairs"] == 12, (
            "Correlations must use one validated mean per independent sample "
            "(12), never the 36 replicate rows.")
        assert res["replicate_qc"]["validated_means_df"].shape[0] == 12

    def test_mixed_replicate_structure_requires_confirmation(self):
        rows = triplicate_rows("S01", {})
        rows += triplicate_rows("S02", {})[:2]
        rows += triplicate_rows("S03", {})[:1]
        df = make_df(rows)
        res = run(df)
        st = res["structure"]
        assert st["confirmed"] is False
        assert "Dataset structure requires user confirmation." in st["note"]

    def test_outlier_preserved_not_removed(self):
        df = pd.read_csv(ROOT / "data" / "synthetic_test_data.csv")
        original_k = df.loc[df["Sample_ID"] == "S08", "K"].iloc[0]
        res = run(df.drop(columns=["Dataset_Note"]))
        assert res["raw_df"].loc[res["raw_df"]["Sample_ID"] == "S08",
                                 "K"].iloc[0] == float(original_k)


# ---------------------------------------------------------------------------
# 34. The supplied example sample
# ---------------------------------------------------------------------------
_S01_CACHE = {}


def s01_result():
    if "result" not in _S01_CACHE:
        df = pd.read_csv(ROOT / "data" / "example_S01.csv",
                         dtype=str, keep_default_na=False)
        _S01_CACHE["result"] = run(df)
    return _S01_CACHE["result"]


class TestExampleS01:
    EXPECTED = {
        "pH": "Alkaline", "EC": "Normal", "OC": "High", "N": "High",
        "P": "Very High", "K": "High", "S": "Sufficient",
        "Zn": "Sufficient", "Fe": "Sufficient", "Mn": "Sufficient",
        "Cu": "Sufficient", "B": "Deficient"}

    def test_expected_categories(self):
        for param, expected in self.EXPECTED.items():
            got = category(s01_result(), "S01", param)
            assert got == expected, f"{param}: expected {expected}, got {got}"

    def test_micronutrients_verified_not_rejected(self):
        for param in ("Cu", "Fe", "Zn", "Mn"):
            rec = s01_result()["classifications"]["S01"][param]
            row = assessment(s01_result(), "S01", param)
            assert rec["category"] == "Sufficient"
            assert rec["verify_recommendation"], f"{param} should carry verify text"
            assert "No upper permissible limit configured" in \
                rec["upper_limit_message"]
            assert row["Acceptable"].startswith("Yes"), (
                f"{param} remains analytically acceptable")
            assert "not an upper-limit violation" in \
                row["Internal Consistency Assessment"]

    def test_counts_and_overall(self):
        s = s01_result()["verification"]["samples"]["S01"]
        assert s["overall_status"] == "ACCEPTABLE WITH VERIFICATION"
        c = s["counts"]
        assert c["invalid"] == 0
        assert c["missing"] == 0
        assert c["fertility_deficiencies"] == 1
        assert c["very_high"] == 1
        flags = " ".join(s["major_flags"])
        assert "pH vs Fe" in flags
        assert "pH vs Zn" in flags
        assert "pH vs Mn" in flags
        assert "pH vs Cu" in flags

    def test_relationship_narrative_present(self):
        findings = s01_result()["findings"]["S01"]
        ph_zn = next(f for f in findings if f["rule"] == "pH vs Zn")
        assert ph_zn["result"] == "verification_flag"
        oc_n = next(f for f in findings if f["rule"] == "OC vs N")
        assert oc_n["result"] == "plausible"

    def test_raw_values_unchanged(self):
        raw = s01_result()["original_df"]
        assert raw.loc[0, "pH"] == "8.82"
        assert raw.loc[0, "OC"] == "1.5825"
        assert raw.loc[0, "B"] == "0.138"
        canon = s01_result()["raw_df"]
        assert canon.loc[0, "pH"] == "8.82"


# ---------------------------------------------------------------------------
# Cross-cutting guarantees
# ---------------------------------------------------------------------------
class TestGuarantees:
    def test_thresholds_are_configuration_driven(self):
        agent = RangeClassificationAgent(copy.deepcopy(THRESHOLDS), CONFIG)
        baseline = agent.classify("P", 80.67)["category"]
        th = copy.deepcopy(THRESHOLDS)
        th["parameters"]["P"]["categories"][2]["rule"] = \
            "22.4 < value <= 200 kg/ha"
        modified = RangeClassificationAgent(th, CONFIG).classify("P", 80.67)
        assert baseline == "Very High"
        assert modified["category"] == "High"
        assert modified["assessment_range"] == "22.4 < value <= 200 kg/ha"

    def test_fertility_vs_validity_distinction(self):
        df = make_df([sample_row(B=0.2, P=60)])
        res = run(df)
        b_row = assessment(res, "S01", "B")
        assert b_row["Category"] == "Deficient"
        assert b_row["Acceptable"].startswith("Yes")
        p_row = assessment(res, "S01", "P")
        assert p_row["Category"] == "Very High"
        assert p_row["Acceptable"].startswith("Yes")

    def test_interrelationship_never_declares_wrong(self):
        df = make_df([{"Sample_ID": "S01", "pH": 8.9, "EC": 520, "OC": 0.72,
                       "N": 480, "P": 30.5, "K": 350, "S": 14.2, "Zn": 14.0,
                       "Fe": 11.5, "Mn": 21.0, "Cu": 2.4, "B": 0.9}])
        res = run(df)
        for finding in res["findings"]["S01"]:
            text = (str(finding.get("observation", "")) +
                    str(finding.get("recommendation", ""))).lower()
            assert not ("wrong" in text and "does not declare" not in text), (
                f"finding declares a measurement wrong: {finding}")
            assert finding["result"] in {"verification_flag", "plausible",
                                         "context_note"}

    def test_units_declared_and_not_converted(self):
        report = run(make_df([sample_row()]))["unit_report"]
        assert report["EC"]["declared_unit"].startswith("µS/cm")
        assert report["S"]["declared_unit"] == "ppm"
        assert all(info["consistent"] for info in report.values())

    def test_accuracy_not_claimed_without_reference(self):
        res = run(make_df([sample_row()]))
        assert "reference_result" not in res

    def test_reference_module_metrics(self):
        from analysis.reference_validation import validate_against_reference

        rapid = pd.DataFrame(
            {"pH": [7.0, 6.5, 8.1], "OC": [0.6, 0.4, 0.9]},
            index=["A", "B", "C"])
        ref = pd.DataFrame({
            "Sample_ID": ["A", "B", "C"],
            "pH": [7.1, 6.4, 8.3],
            "OC": [0.62, 0.41, 0.85]})
        out = validate_against_reference(rapid, ref, THRESHOLDS, CONFIG)
        ph = next(m for m in out["parameters"] if m["Parameter"] == "pH")
        assert ph["n"] == 3
        assert ph["Bias (mean rapid - reference)"] == pytest.approx(
            (-0.1 + 0.1 - 0.2) / 3, abs=1e-3)
        assert ph["MAE"] == pytest.approx((0.1 + 0.1 + 0.2) / 3, abs=1e-3)
        pair = next(p for p in out["pairs"]
                    if p["Sample_ID"] == "A" and p["Parameter"] == "pH")
        assert pair["Difference (rapid - reference)"] == pytest.approx(-0.1)

    def test_excel_and_markdown_reports_written(self, tmp_path):
        from analysis.pipeline import write_reports

        res = run(pd.read_csv(ROOT / "data" / "example_S01.csv"),
                  label="report_check")
        paths = write_reports(res, THRESHOLDS, CONFIG, output_dir=tmp_path,
                              input_path="example_S01.csv")
        import openpyxl

        wb = openpyxl.load_workbook(paths["excel_path"])
        expected_sheets = ["Raw_Data", "Data_Validation", "Triplicate_QC",
                           "Sample_Means", "Soil_Health_Assessment",
                           "Interrelationship_Check", "Correlation_Matrix",
                           "Outlier_Check", "Overall_Summary", "Recommendations"]
        assert wb.sheetnames == expected_sheets
        na_cells = []
        for name in ("Triplicate_QC", "Correlation_Matrix"):
            ws = wb[name]
            first = ws.cell(row=1, column=1).value
            na_cells.append(first)
        assert all(v and "Not applicable" in str(v) for v in na_cells)
        md = Path(paths["markdown_path"]).read_text(encoding="utf-8")
        assert "Alkaline" in md and "Very High" in md
        assert "does not establish analytical accuracy" in md

    def test_trail_of_original_columns_in_raw_data_sheet(self, tmp_path):
        from analysis.pipeline import run_pipeline, write_reports

        df = pd.read_csv(ROOT / "data" / "synthetic_test_data.csv")
        res = run_pipeline(df.copy(), THRESHOLDS, CONFIG, run_label="rawcheck",
                           original_df=df.copy())
        paths = write_reports(res, THRESHOLDS, CONFIG, output_dir=tmp_path,
                              input_path="syn.csv")
        import openpyxl

        ws = openpyxl.load_workbook(paths["excel_path"])["Raw_Data"]
        headers = [ws.cell(row=1, column=j).value
                   for j in range(1, ws.max_column + 1)]
        assert "Dataset_Note" in headers
        assert "ORGANIC_CARBON" not in headers
