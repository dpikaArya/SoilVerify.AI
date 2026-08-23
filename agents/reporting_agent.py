"""Agent 7: Reporting Agent.

Produces the Excel workbook soil_health_assessment.xlsx with the ten mandated
sheets and a human-readable markdown report. Statistically inapplicable sheets
receive the configured 'Not applicable' text and are never left blank. All
numbers come from deterministic upstream calculations; this agent only renders.
"""

from __future__ import annotations

import re

import pandas as pd

from analysis.config_loader import PARAM_ORDER


def _slug(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", str(text)).strip("_")
    return slug or "run"


def _fmt(value):
    if value is None:
        return ""
    if isinstance(value, float):
        if value != value:  # NaN
            return ""
        return round(value, 4)
    return value


class ReportingAgent:
    NAME = "Agent 7 - Reporting"

    def __init__(self, thresholds, config):
        self.thresholds = thresholds
        self.config = config
        self.not_applicable = (config.get("reporting", {}) or {}).get(
            "not_applicable_text", "Not applicable for this dataset.")

    # ------------------------------------------------------------------
    def write_all(self, result: dict, output_dir, input_path=None) -> dict:
        output_dir.mkdir(parents=True, exist_ok=True)
        label = _slug(result.get("run_label", "run"))
        excel_name = ((self.config.get("reporting", {}) or {})
                      .get("excel_filename", "soil_health_assessment.xlsx"))
        md_stem = ((self.config.get("reporting", {}) or {})
                   .get("markdown_filename_stem", "soil_health_report"))
        excel_path = output_dir / (f"{label}_{excel_name}" if label != "run" else excel_name)
        md_path = output_dir / f"{label}_{md_stem}.md"
        self.write_excel(result, excel_path, input_path=input_path)
        self.write_markdown(result, md_path, input_path=input_path)
        paths = {"excel_path": excel_path, "markdown_path": md_path}
        if result.get("reference_result"):
            from analysis.reference_validation import write_reference_workbook
            ref_path = output_dir / f"{label}_reference_validation.xlsx"
            write_reference_workbook(result["reference_result"], ref_path)
            paths["reference_path"] = ref_path
        return paths

    # ------------------------------------------------------------------
    def write_excel(self, result: dict, excel_path, input_path=None):
        with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
            wb = writer.book
            self._sheet_raw_data(writer, result, input_path)
            self._sheet_data_validation(writer, result)
            self._sheet_method_validation(writer, result)
            self._sheet_triplicate_qc(writer, result)
            self._sheet_sample_means(writer, result)
            self._sheet_assessment(writer, result)
            self._sheet_interrelationship(writer, result)
            self._sheet_correlation(writer, result)
            self._sheet_outliers(writer, result)
            self._sheet_summary(writer, result)
            self._sheet_scores(writer, result)
            self._sheet_recommendations(writer, result)
            self._sheet_verification_records(writer, result)
            for ws in wb.worksheets:
                self._format_sheet(ws)

    def _format_sheet(self, ws):
        from openpyxl.styles import Font
        bold = Font(bold=True)
        widths = {}
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                col = cell.column_letter
                lengths = widths.setdefault(col, 0)
                widths[col] = max(lengths, min(len(str(cell.value)), 60))
        for col, width in widths.items():
            ws.column_dimensions[col].width = min(width + 2, 62)

    def _put_table(self, ws, row, title=None, header=None, rows=None):
        from openpyxl.styles import Font
        bold = Font(bold=True)
        if title:
            c = ws.cell(row=row, column=1, value=title)
            c.font = bold
            row += 2
        if header:
            for j, h in enumerate(header, start=1):
                ws.cell(row=row, column=j, value=h).font = bold
            row += 1
        for r in (rows or []):
            for j, v in enumerate(_fmt_row(r), start=1):
                ws.cell(row=row, column=j, value=v)
            row += 1
        return row + 2

    # ------------------------------------------------------------------
    def _sheet_raw_data(self, writer, result, input_path):
        sheet = "Raw_Data"
        df = result.get("original_df")
        if df is None:
            df = result.get("raw_df")
        if df is None or len(df) == 0:
            pd.DataFrame({"Raw_Data": ["No input rows."]}).to_excel(
                writer, sheet_name=sheet, index=False)
            return
        out = df.copy()
        out.to_excel(writer, sheet_name=sheet, index=False)

    def _sheet_data_validation(self, writer, result):
        sheet = "Data_Validation"
        ws = writer.book.create_sheet(sheet)
        v = result
        row = 1
        st = v["structure"]
        row = self._put_table(ws, row, title="Dataset structure",
                              header=["Property", "Value"],
                              rows=[["Structure type", st.get("type")],
                                    ["Confirmed", st.get("confirmed")],
                                    ["Note", st.get("note") or ""]])
        renames = v.get("renames") or {}
        row = self._put_table(ws, row, title="Column renames applied",
                              header=["Original column", "Canonical"],
                              rows=[[k, val] for k, val in renames.items()] or
                                   [["(none)", "(none)"]])
        row = self._put_table(ws, row, title="Missing parameter columns",
                              header=["Parameter"],
                              rows=[[p] for p in v.get("missing_param_columns", [])] or
                                   [["(none)"]])
        row = self._put_table(ws, row, title="Structural issues",
                              header=["Issue"],
                              rows=[[i] for i in v.get("issues", [])] or
                                   [["None detected."]])
        units = []
        for p, info in (v.get("unit_report") or {}).items():
            units.append([p, info.get("declared_unit"), info.get("configured_default"),
                          info.get("consistent")])
        row = self._put_table(ws, row, title="Unit declarations (never silently converted)",
                              header=["Parameter", "Declared unit (thresholds.yaml)",
                                      "Configured default", "Consistent"],
                              rows=units)
        cells = [[c["sample_id"], c.get("replicate"), c["parameter"],
                  repr(c["raw_value"]), c["numeric"], c["status"],
                  ", ".join(c["flags"]), " | ".join(c["notes"])]
                 for c in v.get("cells", [])]
        self._put_table(ws, row, title="Cell level validation",
                        header=["Sample_ID", "Replicate", "Parameter", "Raw value",
                                "Parsed value", "Status", "Flags", "Notes"],
                        rows=cells)

    def _sheet_method_validation(self, writer, result):
        sheet = "Method_Validation"
        ws = writer.book.create_sheet(sheet)
        mv = result.get("method_validation") or {}
        findings = mv.get("findings") or []
        rows = [[f["sample_id"], f["parameter"], f["severity"], f["code"],
                 f["message"], f.get("action") or ""] for f in findings]
        if not rows:
            rows = [["-", "-", "-", "-",
                     "No method identity or unit findings; assumed dictionary "
                     "methods where not declared.", "-"]]
        self._put_table(ws, 1, title=(
            "Analytical validation against the exact laboratory method "
            "dictionary. Hard errors indicate analytical method or unit "
            "inconsistency; soft notes never invalidate a measurement."),
            header=["Sample ID", "Parameter", "Severity", "Code", "Message",
                    "Recommended Action"], rows=rows)

    def _sheet_scores(self, writer, result):
        sheet = "Quality_Scores"
        ws = writer.book.create_sheet(sheet)
        scores = result.get("scores") or {}
        comp = scores.get("components", {})
        row = self._put_table(ws, 1, title=(
            "Four independent scores (0-100). Deductions and weights are "
            "configurable laboratory validation parameters and require "
            "laboratory validation before external use."),
            header=["Score", "Value"],
            rows=[["Analytical Quality Score",
                   scores.get("analytical_quality_score")],
                  ["Range Classification Score",
                   scores.get("range_classification_score")],
                  ["Relationship Consistency Score",
                   scores.get("relationship_consistency_score")],
                  ["Overall Confidence Score",
                   scores.get("overall_confidence_score")]])
        detail_rows = [[k, v] for k, v in comp.items() if
                       not isinstance(v, dict)]
        penalty_rows = [[f"penalty: {k}", v] for k, v in
                        (comp.get("penalties_applied") or {}).items()]
        weight_rows = [[f"weight: {k}", v] for k, v in
                       (comp.get("weights_used") or {}).items()]
        self._put_table(ws, row, title="Score components",
                        header=["Component", "Value"],
                        rows=detail_rows + penalty_rows + weight_rows)

    def _sheet_verification_records(self, writer, result):
        from analysis.records import RECORD_FIELDS

        sheet = "Verification_Records"
        ws = writer.book.create_sheet(sheet)
        records = result.get("records") or []
        if not records:
            ws.cell(row=1, column=1, value=self.not_applicable)
            return
        rows = [[rec.get(field) for field in RECORD_FIELDS] for rec in records]
        self._put_table(ws, 1, title=(
            "Flat verification records retaining complete analytical lineage "
            "(original units preserved alongside normalized values)."),
            header=RECORD_FIELDS, rows=rows)

    def _max_replicates(self, result):
        reps = result["replicate_qc"]["per_sample_param"]
        n = 0
        for pmap in reps.values():
            for rec in pmap.values():
                n = max(n, rec["n_provided"])
        return n

    def _sheet_triplicate_qc(self, writer, result):
        sheet = "Triplicate_QC"
        ws = writer.book.create_sheet(sheet)
        reps = result["replicate_qc"]["per_sample_param"]
        max_reps = self._max_replicates(result)
        if max_reps <= 1:
            ws.cell(row=1, column=1, value=self.not_applicable)
            return
        header = (["Sample ID", "Parameter"] +
                  [f"R{i}" for i in range(1, max_reps + 1)] +
                  ["Mean", "Median", "SD", "CV%", "Minimum", "Maximum", "Range",
                   "Replicate Status", "Validated Mean", "Recommended Action"])
        rows = []
        for sid in reps:
            pmap = reps[sid]
            for param in PARAM_ORDER:
                rec = pmap.get(param)
                if rec is None:
                    continue
                raw = [_fmt_cell(v) for v in rec["raw_values"]]
                raw += [""] * (max_reps - len(raw))
                s = rec["stats"]
                cv_txt = (round(s["cv_pct"], 2) if s["cv_pct"] is not None
                          else (s["cv_note"] or ""))
                validated = s["mean"] if rec["all_valid"] else "Not available"
                rows.append([sid, param] + raw +
                            [_fmt(s["mean"]), _fmt(s["median"]), _fmt(s["sd"]),
                             cv_txt, _fmt(s["min"]), _fmt(s["max"]), _fmt(s["range"]),
                             rec["replicate_status"], validated,
                             rec["recommended_action"] or ""])
        self._put_table(ws, 1, title=(
            "Replicate precision (SD = sample SD, n-1). Screening CV bands are "
            "laboratory review aids, not universal ICAR acceptance limits."),
            header=header, rows=rows)

    def _sheet_sample_means(self, writer, result):
        sheet = "Sample_Means"
        ws = writer.book.create_sheet(sheet)
        means_df = result["replicate_qc"]["validated_means_df"]
        if means_df is None or len(means_df) == 0:
            ws.cell(row=1, column=1, value=self.not_applicable)
            return
        out = means_df.reset_index().copy()
        for col in PARAM_ORDER:
            if col in out.columns:
                out[col] = out[col].map(lambda v: "Not available"
                                        if v is None or v != v else v)
        row = self._put_table(ws, 1, title=(
            "Validated sample means. A mean qualifies as the primary reported "
            "value ONLY when all contributing replicates were valid."),
            header=list(out.columns),
            rows=out.astype(object).values.tolist())

    def _assessment_header(self, result):
        has_replicates = self._max_replicates(result) > 1
        value_col = "Mean Value" if has_replicates else "Sample Value"
        return ["Parameter", value_col, "Unit", "Assessment Range", "Category",
                "Acceptable", "Internal Consistency Assessment",
                "Final Decision", "Recommended Action"]

    def _sheet_assessment(self, writer, result):
        sheet = "Soil_Health_Assessment"
        ws = writer.book.create_sheet(sheet)
        header = self._assessment_header(result)
        samples = result["verification"]["samples"]
        row = 1
        for sid, res in samples.items():
            rows = []
            for a in res["assessments"]:
                rows.append([a["Parameter"],
                             _fmt(a.get("Value Used")),
                             a.get("Unit"),
                             a.get("Assessment Range"),
                             a.get("Category"),
                             a.get("Acceptable"),
                             a.get("Internal Consistency Assessment"),
                             a.get("Final Decision", ""),
                             a.get("Recommended Action") or ""])
            row = self._put_table(ws, row,
                                  title=f"Sample {sid} - Overall status: "
                                        f"{res['overall_status']} | Final "
                                        f"decision: {res.get('final_decision')}",
                                  header=header, rows=rows)

    def _sheet_interrelationship(self, writer, result):
        sheet = "Interrelationship_Check"
        ws = writer.book.create_sheet(sheet)
        rows = []
        for sid, findings in (result.get("findings") or {}).items():
            for f in findings:
                rows.append([sid, f["rule"], ", ".join(f["parameters"]),
                             f["observation"], f["expectation"], f["result"],
                             f.get("recommendation") or ""])
        if not rows:
            rows = [["(none)", "-", "-", "No interrelationship flags triggered.", "-",
                     "-", "-"]]
        self._put_table(ws, 1, title=(
            "Qualitative physicochemical relationship check. Findings are "
            "verification recommendations only; they never declare a measurement wrong."),
            header=["Sample ID", "Rule", "Parameters", "Observation", "Expectation",
                    "Result", "Recommendation"], rows=rows)

    def _matrix_from_rows(self, rows, params):
        mat = pd.DataFrame("", index=params, columns=params, dtype=object)
        for r in rows:
            mat.loc[r["parameter_1"], r["parameter_2"]] = r["r"]
            mat.loc[r["parameter_2"], r["parameter_1"]] = r["r"]
        for p in params:
            mat.loc[p, p] = 1.0
        return mat

    def _sheet_correlation(self, writer, result):
        sheet = "Correlation_Matrix"
        ws = writer.book.create_sheet(sheet)
        stats = result.get("statistics") or {}
        if not stats.get("applicable") or not (stats.get("pearson") or []):
            ws.cell(row=1, column=1, value=self.not_applicable)
            ws.cell(row=3, column=1, value=stats.get("reason") or
                    stats.get("correlation_note") or "")
            return
        means_df = result["replicate_qc"]["validated_means_df"]
        params = [p for p in PARAM_ORDER if p in means_df.columns]
        row = 1
        for method in ("pearson", "spearman"):
            trows = stats.get(method) or []
            if not trows:
                continue
            mat = self._matrix_from_rows(trows, params)
            row = self._put_table(ws, row,
                                  title=f"{method.capitalize()} correlation coefficients "
                                        f"(rows = independent samples; validated means)",
                                  header=["Parameter"] + list(mat.columns),
                                  rows=[[idx] + list(vals) for idx, vals in
                                        mat.iterrows()])
            sig_rows = [[r["parameter_1"], r["parameter_2"], r["n_pairs"], r["r"],
                         r["p_value"], r["strength"],
                         r.get(f"significant_at_{self._alpha():g}"), r["note"]]
                        for r in trows]
            row = self._put_table(ws, row, title=f"{method.capitalize()} detail",
                                  header=["Parameter 1", "Parameter 2", "n", "r",
                                          "p value", "Strength (|r|)", "Significant",
                                          "Note"],
                                  rows=sig_rows)
        self._put_table(ws, row, title="Strength bands (absolute r)",
                        header=["Range", "Band"],
                        rows=[["0.00 to <0.20", "Very weak"],
                              ["0.20 to <0.40", "Weak"],
                              ["0.40 to <0.60", "Moderate"],
                              ["0.60 to <0.80", "Strong"],
                              ["0.80 to 1.00", "Very strong"]])

    def _alpha(self):
        return float((self.config.get("statistics", {}) or {}).get("alpha", 0.05))

    def _sheet_outliers(self, writer, result):
        sheet = "Outlier_Check"
        ws = writer.book.create_sheet(sheet)
        stats = result.get("statistics") or {}
        if not stats.get("applicable"):
            ws.cell(row=1, column=1, value=self.not_applicable)
            return
        flags = stats.get("outliers") or []
        oc = (self.config.get("outliers", {}) or {})
        row = self._put_table(ws, 1, title=(
            f"Outlier screening (IQR factor {oc.get('iqr_factor', 1.5)}; modified z "
            f"threshold {oc.get('modified_z_threshold', 3.5)}). Outliers are flagged "
            f"for verification and preserved; they are never removed."),
            header=["Parameter", "Sample ID", "Value", "IQR fence flag",
                    "Modified z", "Modified z flag", "Action"],
            rows=[[f["parameter"], f["sample_id"], f["value"], f["iqr_fence_flag"],
                   f["modified_z"], f["modified_z_flag"], f["action"]] for f in flags]
            or [["-", "-", "-", "-", "-", "-", "No observations beyond screening limits."]])

    def _sheet_summary(self, writer, result):
        sheet = "Overall_Summary"
        ws = writer.book.create_sheet(sheet)
        st = result["structure"]
        rows = []
        for sid, res in result["verification"]["samples"].items():
            c = res["counts"]
            rows.append([sid, res["overall_status"], c["acceptable"],
                         c["requiring_verification"], c["invalid"], c["missing"],
                         c["fertility_deficiencies"], c["very_high"],
                         " | ".join(res["major_flags"]) or "None"])
        row = self._put_table(ws, 1, title="Overall summary",
                              header=["Sample ID", "Overall Status", "Number Acceptable",
                                      "Number Requiring Verification", "Number Invalid",
                                      "Number Missing", "Fertility Deficiencies",
                                      "Very High Values", "Major Interrelationship Flags"],
                              rows=rows)
        row = self._put_table(ws, row, title="Dataset",
                              header=["Property", "Value"],
                              rows=[["Structure", st.get("type")],
                                    ["Structure confirmed", st.get("confirmed")],
                                    ["Structure note", st.get("note") or ""],
                                    ["Input file", str(result.get("input_file") or "")]])
        self._put_table(ws, row, title="Mandatory interpretive caveats",
                        header=["Statement"],
                        rows=[["Internal consistency does not establish analytical accuracy. "
                               "Analytical accuracy requires comparison with an accepted "
                               "reference method or laboratory."],
                              ["Verification Required does not mean wrong; Deficient or "
                               "Very High does not mean analytically incorrect; Acceptable "
                               "does not mean analytically accurate."],
                              ["Replicate precision (low CV) is not proof of accuracy."]])

    def _sheet_recommendations(self, writer, result):
        sheet = "Recommendations"
        ws = writer.book.create_sheet(sheet)
        rows = []
        for sid, res in result["verification"]["samples"].items():
            rows.append([sid, res["overall_status"], res["recommended_action_summary"]])
        row = self._put_table(ws, 1, title="Recommended laboratory actions",
                              header=["Sample ID", "Overall Status",
                                      "Recommended Laboratory Action"], rows=rows)
        neg = result["verification"].get("negative_reports") or []
        neg_rows = [[n["Sample_ID"], n["Parameter"], n["Replicate"],
                     n["Original Value"], n["Negative Value Status"], n["Reason"],
                     n["Recommended Action"]] for n in neg]
        self._put_table(ws, row,
                        title="Negative value register (originals preserved unmodified)",
                        header=["Sample ID", "Parameter", "Replicate", "Original Value",
                                "Negative Value Status", "Reason", "Recommended Action"],
                        rows=neg_rows or [["-", "-", "-", "-", "None detected.", "-", "-"]])

    # ------------------------------------------------------------------
    def write_markdown(self, result: dict, md_path, input_path=None):
        lines = []
        st = result["structure"]
        lines.append("# SoilVerify.AI - Soil Health Card Parameter Verification Report")
        lines.append("")
        lines.append(f"- Run label: {result.get('run_label')}")
        if input_path is not None:
            lines.append(f"- Input file: `{input_path}`")
        lines.append(f"- Dataset structure: **{st.get('type')}** "
                     f"(confirmed: {st.get('confirmed')})")
        if st.get("note"):
            lines.append(f"- Structure note: {st['note']}")
        if result.get("renames"):
            pairs = ", ".join(f"`{k}` -> `{v}`" for k, v in result["renames"].items())
            lines.append(f"- Column renames applied: {pairs}")
        lines.append("")
        lines.append("> **Core caveat:** Internal consistency does not establish "
                     "analytical accuracy. Analytical accuracy requires comparison "
                     "with an accepted reference method or laboratory.")
        lines.append("")
        scores = result.get("scores") or {}
        if scores:
            lines.append("## Independent quality scores")
            lines.append("")
            lines.append("| Score | Value (0-100) |")
            lines.append("|---|---|")
            lines.append(f"| Analytical Quality Score | {scores.get('analytical_quality_score')} |")
            lines.append(f"| Range Classification Score | {scores.get('range_classification_score')} |")
            lines.append(f"| Relationship Consistency Score | {scores.get('relationship_consistency_score')} |")
            lines.append(f"| Overall Confidence Score | {scores.get('overall_confidence_score')} |")
            lines.append("")
            lines.append(f"> {scores.get('status_note', '')}")
            lines.append("")
        lines.append("## Overall summary")
        lines.append("")
        lines.append("| Sample ID | Overall Status | Final Decision | Acceptable | Requiring "
                     "Verification | Invalid | Missing | Fertility Deficiencies | "
                     "Very High |")
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for sid, res in result["verification"]["samples"].items():
            c = res["counts"]
            lines.append(f"| {sid} | {res['overall_status']} | "
                         f"{res.get('final_decision') or ''} | {c['acceptable']} | "
                         f"{c['requiring_verification']} | {c['invalid']} | "
                         f"{c['missing']} | {c['fertility_deficiencies']} | "
                         f"{c['very_high']} |")
        lines.append("")
        has_replicates = self._max_replicates(result) > 1
        value_col = "Mean Value" if has_replicates else "Sample Value"
        for sid, res in result["verification"]["samples"].items():
            lines.append(f"## Sample {sid}")
            lines.append("")
            lines.append(f"**Overall status: {res['overall_status']}** "
                         f"(Final decision: {res.get('final_decision') or ''})")
            lines.append("")
            lines.append("| Parameter | " + value_col + " | Unit | Assessment Range | "
                         "Category | Acceptable | Internal Consistency Assessment | "
                         "Final Decision | Recommended Action |")
            lines.append("|---|---|---|---|---|---|---|---|---|")
            for a in res["assessments"]:
                val = a.get("Value Used")
                val = "" if val is None else (f"{val:g}" if isinstance(val, float) else str(val))
                act = a.get("Recommended Action") or ""
                lines.append(
                    f"| {a['Parameter']} | {val} | {a.get('Unit','')} | "
                    f"{a.get('Assessment Range','')} | {a.get('Category','')} | "
                    f"{a.get('Acceptable','')} | "
                    f"{a.get('Internal Consistency Assessment','')} | "
                    f"{a.get('Final Decision','')} | {act} |")
            method_findings = res.get("method_findings") or []
            if method_findings:
                lines.append("")
                lines.append("**Method identity / unit findings:**")
                for f in method_findings:
                    sev = f.get("severity", "").upper()
                    action = f.get("action") or ""
                    suffix = f" Action: {action}" if action else ""
                    lines.append(f"- [{sev}] {f.get('code')} "
                                 f"({f.get('parameter')}): {f.get('message')}"
                                 f"{suffix}")
            if res["major_flags"]:
                lines.append("")
                lines.append("**Major interrelationship flags:**")
                for flag in res["major_flags"]:
                    lines.append(f"- {flag}")
            lines.append("")
            lines.append(f"**Recommended laboratory action:** "
                         f"{res['recommended_action_summary']}")
            lines.append("")
        neg = result["verification"].get("negative_reports") or []
        lines.append("## Negative value register")
        lines.append("")
        if neg:
            lines.append("| Sample ID | Parameter | Replicate | Original Value | "
                         "Status | Reason |")
            lines.append("|---|---|---|---|---|---|")
            for n in neg:
                lines.append(f"| {n['Sample_ID']} | {n['Parameter']} | "
                             f"{n['Replicate']} | {n['Original Value']} | "
                             f"{n['Negative Value Status']} | {n['Reason']} |")
        else:
            lines.append("None detected.")
        lines.append("")
        stats = result.get("statistics") or {}
        if stats.get("applicable"):
            lines.append("## Population level statistics (independent samples)")
            lines.append("")
            for method in ("pearson", "spearman"):
                trows = stats.get(method) or []
                notable = [r for r in trows
                           if r["strength"] in {"Moderate", "Strong", "Very strong"}]
                lines.append(f"### {method.capitalize()} correlation")
                lines.append("")
                if notable:
                    lines.append("| Pair | n | r | p | Strength | Significant |")
                    lines.append("|---|---|---|---|---|---|")
                    for r in notable:
                        lines.append(
                            f"| {r['parameter_1']} vs {r['parameter_2']} | "
                            f"{r['n_pairs']} | {r['r']} | {r['p_value']} | "
                            f"{r['strength']} | {r.get(f'significant_at_{self._alpha():g}')} |")
                else:
                    lines.append("No moderate-or-stronger correlations detected.")
                lines.append("")
            flags = stats.get("outliers") or []
            lines.append("### Outlier screening")
            lines.append("")
            if flags:
                for f in flags:
                    lines.append(f"- {f['sample_id']} - {f['parameter']} = {f['value']}: "
                                 f"flagged for verification ({'IQR fence' if f['iqr_fence_flag'] else ''}"
                                 f"{' +' if f['iqr_fence_flag'] and f['modified_z_flag'] else ''}"
                                 f"{'modified z' if f['modified_z_flag'] else ''}). Original value preserved.")
            else:
                lines.append("No observations beyond screening limits.")
            lines.append("")
            if stats.get("pca_note"):
                lines.append(stats["pca_note"])
                lines.append("")
            elif stats.get("pca"):
                pca = stats["pca"]
                ratios = ", ".join(f"PC{i+1}: {r:.1%}" for i, r in
                                   enumerate(pca["explained_variance_ratio"]))
                lines.append(f"PCA on {pca['n_samples']} independent samples "
                             f"(standardized). Explained variance - {ratios}. PCA is an "
                             "exploratory structure summary, never an accuracy test.")
                lines.append("")
        else:
            lines.append("## Population level statistics")
            lines.append("")
            reason = stats.get("reason") or \
                "Population level statistics require multiple independent soil samples."
            if len(result["verification"]["samples"]) == 1:
                n_reps = self._max_replicates(result)
                if n_reps > 1:
                    lines.append("Triplicate precision can be assessed. Population level "
                                 "parameter correlations cannot be assessed from a single "
                                 "independent soil sample.")
                else:
                    lines.append(reason)
                lines.append("")
            else:
                lines.append(reason)
                lines.append("")
        lines.append("## Interpretive limitations")
        lines.append("")
        for item in [
            "Thresholds originate solely from thresholds.yaml; none are invented at runtime.",
            "Micronutrient deficiency thresholds are not upper permissible limits; no upper "
            "limits are configured unless supplied.",
            "CV repeatability bands are laboratory screening aids, not universal ICAR "
            "acceptance limits.",
            "Kjeldahl determines Total N by default; a Kjeldahl result labelled Available N "
            "is a method identity conflict unless the laboratory procedure is documented as "
            "validated for Available N.",
            "kg/ha and mg/kg are never silently converted; EC µS/cm values are normalized to "
            "dS/m internally while the reporting unit is retained.",
            "Relationship findings are soft: they never become hard analytical errors and "
            "never declare a measurement wrong.",
            "Fertility classification, internal consistency, replicate precision, analytical "
            "plausibility and analytical accuracy remain distinct concepts throughout.",
            "Synthetic datasets, when used, are clearly labelled and do not represent real "
            "soil measurements.",
        ]:
            lines.append(f"- {item}")
        lines.append("")
        md_path.write_text("\n".join(lines), encoding="utf-8")


def _fmt_cell(v):
    if v is None:
        return ""
    if isinstance(v, float) and v != v:
        return ""
    return v


def _fmt_row(row):
    return [_fmt_cell(v) for v in row]
