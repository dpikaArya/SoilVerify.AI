"""Four independent scores for SoilVerify.AI.

All deductions and weights come from thresholds.yaml (scoring_config) and are
labelled there as configurable laboratory validation parameters. Scores are
independent: relationship consistency can never override a confirmed
analytical method or unit error (hierarchy cap in scoring_config).
"""

from __future__ import annotations


def compute_scores(validation, method_validation, replicate_qc,
                   classifications_by_sample, findings_by_sample, thresholds):
    cfg = thresholds.get("scoring_config", {}) or {}
    deductions = cfg.get("deductions", {}) or {}
    rel_pen = cfg.get("relationship_flag_penalty", {}) or {}
    weights = cfg.get("overall_confidence_weights", {}) or {}
    max_scale = float(cfg.get("scale_max", 100))
    hard_codes = {"method_identity_conflict", "missing_unit", "unit_mismatch",
                  "invalid_method", "ambiguous_ec_unit", "aas_without_extraction",
                  "invalid_extraction"}

    n_params = 0
    classified = 0
    requires_reference = 0

    analytical_penalty = 0.0
    hard_error_present = False
    method_conflict_present = False

    # --- cell level problems (Level 1 hard analytical errors) ----------
    invalid_statuses = {"NEGATIVE", "NON_NUMERIC", "IMPLAUSIBLE"}
    for cell in validation["cells"]:
        if cell["status"] == "MISSING":
            analytical_penalty += float(deductions.get("missing_parameter", 0))
        elif cell["status"] in invalid_statuses:
            analytical_penalty += float(deductions.get("hard_analytical_error", 0))
            hard_error_present = True

    # --- method validation findings -----------------------------------
    method_penalty = 0.0
    for f in method_validation.get("findings", []):
        code = f.get("code")
        if f.get("severity") != "hard":
            continue
        if code in hard_codes:
            hard_error_present = True
        if code == "method_identity_conflict":
            method_conflict_present = True
            method_penalty += float(deductions.get("method_identity_conflict", 0))
        elif code in {"missing_unit", "unit_mismatch", "ambiguous_ec_unit"}:
            method_penalty += float(deductions.get("missing_unit_or_invalid_unit", 0))
        elif code in {"invalid_method", "aas_without_extraction",
                      "invalid_extraction"}:
            method_penalty += float(deductions.get("method_identity_conflict", 0))

    # --- replicate quality ---------------------------------------------
    replicate_penalty = 0.0
    per_sample_param = replicate_qc.get("per_sample_param", {})
    for sid, pmap in per_sample_param.items():
        for param, rec in pmap.items():
            if rec.get("cv_band") == "Repeat analysis":
                replicate_penalty += float(deductions.get("replicate_repeat_analysis", 0))
            elif rec.get("cv_band") == "Verify":
                replicate_penalty += float(deductions.get("replicate_verify_band", 0))

    # --- range classification score ------------------------------------
    params_cfg = thresholds.get("parameters", {}) or {}
    for sid, cls_map in classifications_by_sample.items():
        for param, rec in cls_map.items():
            n_params += 1
            spec_status_total = (((params_cfg.get(param, {}) or {})
                                  .get("forms", {}) or {}).get("total", {}) or {}).get(
                "threshold_status")
            spec = params_cfg.get(param, {}) or {}
            threshold_missing = (spec.get("threshold_status") ==
                                 "requires_reference_specification") or \
                                (rec.get("category") in
                                 {None, "", "Not assessed - requires reference specification"})
            if threshold_missing and not rec.get("value") is None:
                pass
            if rec.get("category") and rec["category"] not in {
                    "Not assessed", "Not assessed - requires reference specification"}:
                classified += 1
            if rec.get("reference_status") == "requires_reference_specification" or \
                    spec_status_total == "requires_reference_specification":
                requires_reference += 1

    range_score = (classified / n_params * max_scale) if n_params else max_scale

    # --- analytical quality score ---------------------------------------
    total_analytical_penalty = analytical_penalty + method_penalty + replicate_penalty
    analytical_score = max(0.0, max_scale - total_analytical_penalty)

    # --- relationship consistency score ----------------------------------
    penalty = 0.0
    flags = 0
    for sid, findings in findings_by_sample.items():
        for f in findings:
            kind = f.get("result")
            if kind == "verification_flag":
                penalty += float(rel_pen.get("verification_flag", 0))
                flags += 1
    relationship_score = max(0.0, max_scale - penalty)

    # --- overall confidence ----------------------------------------------
    w_a = float(weights.get("analytical_quality", 0.4))
    w_r = float(weights.get("range_classification", 0.2))
    w_c = float(weights.get("relationship_consistency", 0.2))
    w_q = float(weights.get("replicate_quality", 0.2))
    replicate_score = max(0.0, max_scale - replicate_penalty)
    overall = (analytical_score * w_a + range_score * w_r +
               relationship_score * w_c + replicate_score * w_q)

    cap = cfg.get("hierarchy_cap", {}) or {}
    cap_value = float(deductions.get("hard_analytical_error", 40)) if \
        deductions else 40.0
    if hard_error_present and overall > cap_value:
        overall = cap_value

    return {
        "analytical_quality_score": round(analytical_score, 1),
        "range_classification_score": round(range_score, 1),
        "relationship_consistency_score": round(relationship_score, 1),
        "overall_confidence_score": round(overall, 1),
        "components": {
            "n_parameters_assessed": n_params,
            "n_classified": classified,
            "n_requires_reference_specification": requires_reference,
            "hard_method_or_unit_error_present": hard_error_present,
            "method_identity_conflict_present": method_conflict_present,
            "penalties_applied": {
                "cell_level": analytical_penalty,
                "method_level": method_penalty,
                "replicate_level": replicate_penalty,
                "relationship_flags": penalty,
            },
            "weights_used": {
                "analytical_quality": w_a, "range_classification": w_r,
                "relationship_consistency": w_c, "replicate_quality": w_q},
        },
        "status_note": (
            "Scores use configurable laboratory validation parameters from "
            "thresholds.yaml; they require laboratory validation before "
            "external use."),
    }
