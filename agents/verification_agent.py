"""Agent 7: Verification Agent.

Integrates outputs of all upstream agents into per-parameter assessments and an
overall sample status. Adds SoilVerify.AI final decision categories:

  Valid and chemically consistent / Valid but chemically unusual /
  Valid with contextual warning / Analytical method or unit inconsistency /
  Requires laboratory verification

Preserves the distinction between fertility classification, consistency
assessment and verification recommendation, and never treats a fertility
category as proof of analytical error. A confirmed higher-level analytical
error can never be overridden by lower-level relationship findings
(scientific_hierarchy precedence).
"""

from __future__ import annotations

from analysis.config_loader import PARAM_ORDER

DEFICIENCY_CATEGORIES = {"Low", "Deficient"}
INVALID_CELL_STATUSES = {"NEGATIVE", "NON_NUMERIC", "IMPLAUSIBLE"}

STATUS_ACCEPTABLE = "ACCEPTABLE"
STATUS_ACCEPTABLE_VERIFY = "ACCEPTABLE WITH VERIFICATION"
STATUS_VERIFICATION = "VERIFICATION REQUIRED"
STATUS_INCOMPLETE = "INCOMPLETE"

METHOD_UNIT_CODES = {"method_identity_conflict", "missing_unit",
                     "unit_mismatch", "invalid_method", "ambiguous_ec_unit",
                     "aas_without_extraction", "invalid_extraction"}
OTHER_HARD_CODES = set()   # reserved
ESCALATING_SOFT_CODES = {"possible_transcription_error"}


class VerificationAgent:
    NAME = "Agent 7 - Verification"

    def __init__(self, thresholds, config):
        self.thresholds = thresholds
        self.config = config
        self.decisions = thresholds.get("final_decision_categories", {}) or {}

    # ------------------------------------------------------------------
    def assess_sample(self, sample_id, rep_records, classifications,
                      findings, method_findings=None) -> dict:
        """rep_records: {param: replicate QC record}; classifications: {param: cls rec}."""
        method_findings = method_findings or []
        method_hard_by_param = {}
        method_soft_by_param = {}
        for f in method_findings:
            bucket = method_hard_by_param if f.get("severity") == "hard" \
                else method_soft_by_param
            bucket.setdefault(f.get("parameter"), []).append(f)

        rel_flags_by_param = {}
        interp_by_param = {}
        context_by_param = {}
        for f in findings:
            result = f.get("result")
            if result == "verification_flag":
                for p in f.get("parameters", []):
                    rel_flags_by_param.setdefault(p, []).append(f)
            elif result == "interpretation_flag":
                for p in f.get("parameters", []):
                    interp_by_param.setdefault(p, []).append(f)
            elif result == "plausible":
                # Consistent pairs confirm internal coherence; they must not
                # push a parameter into 'Valid but chemically unusual'.
                for p in f.get("parameters", []):
                    context_by_param.setdefault(p, []).append(f)
            elif result == "context_note":
                for p in f.get("parameters", []):
                    context_by_param.setdefault(p, []).append(f)

        assessments = []
        counts = {"acceptable": 0, "requiring_verification": 0, "invalid": 0,
                  "missing": 0, "fertility_deficiencies": 0, "very_high": 0}
        drivers = {"incomplete": False, "verification": False, "verify_with": False}
        major_flags = []
        actions = []
        decisions_seen = []

        for param in PARAM_ORDER:
            if param not in rep_records:
                continue
            rec = rep_records[param]
            cls = classifications.get(param, {})
            row = self._assess_parameter(
                param, rec, cls,
                method_hard_by_param.get(param, []),
                method_soft_by_param.get(param, []),
                rel_flags_by_param.get(param, []),
                interp_by_param.get(param, []),
                context_by_param.get(param, []))
            assessments.append(row)
            decisions_seen.append(row.get("Final Decision"))
            self._tally(row, counts, drivers, actions)
        for f in findings:
            if f.get("result") == "verification_flag":
                drivers["verify_with"] = True
                major_flags.append(
                    f"{f['rule']}: {f['observation']} Recommendation: "
                    f"{f.get('recommendation') or ''}".strip())
        for f in method_findings:
            if f.get("severity") == "hard":
                drivers["verification"] = True
                major_flags.append(
                    f"{f['code']} ({f['parameter']}): {f['message']}")
            elif f.get("code") in ESCALATING_SOFT_CODES:
                # Only actionable soft warnings raise the sample status;
                # informational assumptions stay visible but do not escalate.
                drivers["verify_with"] = True
        status = self._overall_status(drivers)
        return {
            "sample_id": sample_id,
            "assessments": assessments,
            "overall_status": status,
            "final_decision": self._overall_final_decision(decisions_seen),
            "counts": counts,
            "major_flags": major_flags,
            "recommended_actions": actions,
            "recommended_action_summary": (
                "; ".join(actions) if actions else
                "No further action indicated beyond routine laboratory practice."),
        }

    # ------------------------------------------------------------------
    def _final_decision_for(self, param_kind, method_hards, rel_flags, interps,
                            cls):
        d = self.decisions
        if param_kind in {"missing", "invalid_negative", "invalid_other"}:
            return d.get("requires_verification",
                         "Requires laboratory verification")
        if any(h.get("code") in METHOD_UNIT_CODES for h in method_hards):
            return d.get("method_or_unit_inconsistency",
                         "Analytical method or unit inconsistency")
        if rel_flags:
            return d.get("valid_context_warning",
                         "Valid with contextual warning")
        if interps:
            return d.get("valid_unusual", "Valid but chemically unusual")
        return d.get("valid_consistent", "Valid and chemically consistent")

    def _overall_final_decision(self, decisions):
        order = [
            self.decisions.get("method_or_unit_inconsistency"),
            self.decisions.get("requires_verification"),
            self.decisions.get("valid_context_warning"),
            self.decisions.get("valid_unusual"),
            self.decisions.get("valid_consistent"),
        ]
        for candidate in order:
            if candidate in decisions:
                return candidate
        return decisions[-1] if decisions else None

    # ------------------------------------------------------------------
    def _assess_parameter(self, param, rec, cls, method_hards, method_softs,
                          rel_flags, interps, contexts):
        statuses = rec["statuses"]
        unit = cls.get("unit", "")
        value_used = rec["validated_mean"]
        source = rec["primary_value_source"]
        row = {
            "Parameter": param,
            "Value Used": None,
            "Unit": unit,
            "Assessment Range": "",
            "Category": "Not assessed",
            "Acceptable": "Verify",
            "Internal Consistency Assessment": "",
            "Recommended Action": None,
            "Final Decision": "",
            "_kind": "",
        }
        negatives = [c for c in rec["cells"] if c["status"] == "NEGATIVE"]
        invalid_others = [c for c in rec["cells"]
                          if c["status"] in {"NON_NUMERIC", "IMPLAUSIBLE"}]
        missing_all = all(s == "MISSING" for s in statuses)

        if missing_all or len(statuses) == 0:
            row.update(Category="Missing", Acceptable="Verify",
                       **{"Internal Consistency Assessment":
                          "Required parameter unavailable.",
                          "Recommended Action": "Provide the missing measurement.",
                          "Final Decision": self._final_decision_for(
                              "missing", [], [], [], cls),
                          "_kind": "missing"})
            return row
        if negatives:
            shown = ", ".join(f"{c['raw_value']}" for c in negatives)
            reps = ", ".join(str(c.get('replicate') or '?') for c in negatives)
            row.update(
                Category="Not assessed",
                Acceptable="No - Verify",
                **{"Internal Consistency Assessment":
                   f"Invalid negative value(s) detected ({shown}); validated mean not available.",
                   "Final Decision": self._final_decision_for(
                       "invalid_negative", [], [], [], cls)})
            row["Assessment Range"] = ""
            row["Recommended Action"] = (
                "Review calibration, blank correction, extraction, dilution and "
                "transcription; repeat the affected measurement.")
            row["_kind"] = "invalid_negative"
            row["negative_detail"] = {
                "parameter": param, "original_values": [c["raw_value"] for c in negatives],
                "replicates": reps, "unit": unit}
            return row
        if invalid_others:
            bad = ", ".join(f"{c['status'].lower()}" for c in invalid_others)
            row.update(Category="Not assessed", Acceptable="No - Verify",
                       **{"Internal Consistency Assessment":
                          f"Impaired by non-interpretable cell(s): {bad}.",
                          "Recommended Action":
                          "Correct the data handling problem and re-assess.",
                          "Final Decision": self._final_decision_for(
                              "invalid_other", [], [], [], cls)})
            row["_kind"] = "invalid_other"
            return row

        value_text = f"{value_used:g}"
        row["Value Used"] = value_used
        row["Assessment Range"] = cls.get("assessment_range", "")
        row["Category"] = cls.get("category", "Not assessed")

        consistency_parts = []
        acceptable = "Yes"
        if source:
            consistency_parts.append(
                f"{source} (n={rec['n_provided']})" if len(rec["cells"]) > 1
                else "single measurement")
        if rec.get("zero_result"):
            consistency_parts.append(
                "Zero result retained; assess against method reporting limit")
            acceptable = "Yes - with verification"
            row["Recommended Action"] = (
                "Verify zero against method specific reporting limit before release.")
        if rec.get("cv_band") in {"Repeat analysis", "Verify"}:
            cv = rec["stats"]["cv_pct"]
            cv_txt = "not computable" if cv is None else f"{cv:.1f}%"
            consistency_parts.append(
                f"repeatability '{rec['cv_band']}' (CV% {cv_txt})")
            acceptable = max(acceptable, "Yes - with verification")
            row["Recommended Action"] = rec.get("recommended_action")
        if rec["stats"]["cv_note"]:
            consistency_parts.append(f"CV: {rec['stats']['cv_note']}")
        if rec.get("relative_difference_pct") is not None and \
                len(rec["cells"]) == 2:
            consistency_parts.append(
                f"two-replicate relative difference "
                f"{rec['relative_difference_pct']:.1f}%")
        if cls.get("close_to_threshold"):
            consistency_parts.append(
                f"value close to classification boundary {cls['nearest_boundary']:g}")
            acceptable = "Yes - with verification"
        if cls.get("verify_recommendation"):
            consistency_parts.append(
                "substantially above deficiency screening threshold - verify "
                "(not an upper-limit violation)")
            acceptable = "Yes - with verification"
            if not row.get("Recommended Action"):
                row["Recommended Action"] = (
                    "Interpret according to soil type, extraction method and applicable "
                    "reference framework.")
        if cls.get("upper_limit_message"):
            consistency_parts.append(cls["upper_limit_message"])
        if method_softs:
            for f in method_softs[:3]:
                consistency_parts.append(f"note: {f['message']}")
        if method_hards:
            codes = ", ".join(sorted({h["code"] for h in method_hards}))
            messages = "; ".join(h["message"] for h in method_hards)
            consistency_parts.append(
                f"METHODOLOGICAL INCONSISTENCY ({codes}): {messages}")
            acceptable = "No - Verify"
            if not row.get("Recommended Action"):
                row["Recommended Action"] = "; ".join(
                    h.get("action") for h in method_hards if h.get("action"))
            elif any(h.get("action") for h in method_hards):
                row["Recommended Action"] = "; ".join(
                    h.get("action") for h in method_hards if h.get("action"))
        row["Acceptable"] = acceptable
        row["Internal Consistency Assessment"] = (
            "Consistent - " + "; ".join(consistency_parts)) if consistency_parts else "Consistent"
        row["_kind"] = ("method_inconsistency" if method_hards else "valid")
        row["Final Decision"] = self._final_decision_for(
            row["_kind"], method_hards, rel_flags, interps, cls)
        return row

    def _tally(self, row, counts, drivers, actions):
        kind = row.get("_kind")
        if kind == "missing":
            counts["missing"] += 1
            drivers["incomplete"] = True
        elif kind in {"invalid_negative", "invalid_other"}:
            counts["invalid"] += 1
            drivers["verification"] = True
        elif kind == "method_inconsistency":
            counts["requiring_verification"] += 1
            drivers["verification"] = True
        elif row["Acceptable"] == "Yes":
            counts["acceptable"] += 1
        else:
            counts["requiring_verification"] += 1
            drivers["verify_with"] = True
        if row["Category"] in DEFICIENCY_CATEGORIES:
            counts["fertility_deficiencies"] += 1
        if row["Category"] == "Very High":
            counts["very_high"] += 1
        if row.get("Recommended Action"):
            actions.append(f"{row['Parameter']}: {row['Recommended Action']}")

    def _overall_status(self, drivers) -> str:
        if drivers["incomplete"]:
            return STATUS_INCOMPLETE
        if drivers["verification"]:
            return STATUS_VERIFICATION
        if drivers["verify_with"]:
            return STATUS_ACCEPTABLE_VERIFY
        return STATUS_ACCEPTABLE

    # ------------------------------------------------------------------
    def run(self, validation, replicate_qc, classifications_by_sample,
            findings_by_sample, method_result=None):
        samples = list(replicate_qc["per_sample_param"].keys())
        method_findings_by_sample = {}
        for f in (method_result or {}).get("findings", []):
            method_findings_by_sample.setdefault(f["sample_id"], []).append(f)
        results = {}
        negative_reports = []
        for sid in samples:
            res = self.assess_sample(
                sid, replicate_qc["per_sample_param"][sid],
                classifications_by_sample.get(sid, {}),
                findings_by_sample.get(sid, []),
                method_findings_by_sample.get(sid, []))
            results[sid] = res
            res["method_findings"] = method_findings_by_sample.get(sid, [])
            for row in res["assessments"]:
                detail = row.get("negative_detail")
                if detail:
                    neg_rules = self.thresholds.get("negative_value_rules", {}) or {}
                    for orig in detail["original_values"]:
                        negative_reports.append({
                            "Sample_ID": sid,
                            "Parameter": detail["parameter"],
                            "Replicate": detail["replicates"],
                            "Original Value": orig,
                            "Negative Value Status": "Invalid negative value - preserved unmodified",
                            "Reason": str(neg_rules.get(
                                "reason_template",
                                "Negative {parameter} concentration is outside the expected "
                                "analytical domain.").format(parameter=detail["parameter"])),
                            "Recommended Action": str(neg_rules.get(
                                "recommended_action",
                                "Review calibration, blank correction, extraction, dilution "
                                "and transcription; repeat the measurement.")),
                        })
        return {"samples": results, "negative_reports": negative_reports}

    def apply_replicate_drivers(self, verification, replicate_qc):
        """Escalate overall status for replicate-driven concerns (CV bands)."""
        for sid, res in verification["samples"].items():
            param_map = replicate_qc["per_sample_param"].get(sid, {})
            for rec in param_map.values():
                if rec.get("cv_band") == "Repeat analysis":
                    if res["overall_status"] != STATUS_INCOMPLETE:
                        res["overall_status"] = STATUS_VERIFICATION
                        res.setdefault("drivers_note", []).append(
                            "Replicate precision below screening threshold on at least "
                            "one parameter.")
                elif rec.get("n_negative") >= 2:
                    if res["overall_status"] not in {STATUS_INCOMPLETE}:
                        res["overall_status"] = STATUS_VERIFICATION
                        res.setdefault("drivers_note", []).append(
                            "Two or more invalid replicates require procedure review.")
        return verification
