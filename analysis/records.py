"""Verification record data model for SoilVerify.AI.

Builds one flat record per sample/parameter supporting the full analytical
lineage required by the framework data model (Layer 1 through Layer 6):

sample_id, parameter, value, original_unit, normalized_value, normalized_unit,
method, extraction_method, soil_solution_ratio, instrument, replicate_id,
replicate_value, mean, standard_deviation, CV, detection_limit,
calibration_status, QC_status, reference_range, classification,
relationship_flags, anomaly_type, confidence_score, final_interpretation,
verification_status
"""

from __future__ import annotations

RECORD_FIELDS = [
    "sample_id", "parameter", "value", "original_unit",
    "normalized_value", "normalized_unit",
    "method", "extraction_method", "soil_solution_ratio", "instrument",
    "replicate_id", "replicate_value",
    "mean", "standard_deviation", "CV",
    "detection_limit", "calibration_status", "QC_status",
    "reference_range", "classification", "relationship_flags",
    "anomaly_type", "confidence_score", "final_interpretation",
    "verification_status",
]


def _clean(value):
    if value is None:
        return None
    try:
        if value != value:  # NaN
            return None
    except TypeError:
        pass
    return value


def build_records(validation, method_validation, replicate_qc,
                  classifications_by_sample, findings_by_sample, verification,
                  thresholds, scores=None):
    dictionary = thresholds.get("method_dictionary", {}) or {}
    default_units = {}
    # default units are supplied by the caller through validation cells; use
    # normalization records when present.
    norm_by_key = {}
    for rec in method_validation.get("normalization", []):
        key = (rec.get("sample_id"), rec.get("parameter"))
        if key not in norm_by_key:
            norm_by_key[key] = rec

    hard_by_param = {}
    soft_by_param = {}
    for f in method_validation.get("findings", []):
        key = (f["sample_id"], f["parameter"])
        if f["severity"] == "hard":
            hard_by_param.setdefault(key, []).append(f)
        else:
            soft_by_param.setdefault(key, []).append(f)

    rel_by_sample = findings_by_sample or {}

    records = []
    samples = verification.get("samples", {})
    for sid, res in samples.items():
        assessments = {a["Parameter"]: a for a in res["assessments"]}
        pmap = replicate_qc.get("per_sample_param", {}).get(sid, {})
        cls_map = classifications_by_sample.get(sid, {})
        for param in pmap:
            rec_qc = pmap[param]
            cell0 = rec_qc["cells"][0] if rec_qc["cells"] else {}
            norm = norm_by_key.get((sid, param), {})
            cls = cls_map.get(param, {})
            assess_row = assessments.get(param, {})
            hards = hard_by_param.get((sid, param), [])
            softs = soft_by_param.get((sid, param), [])
            spec = dictionary.get(param, {}) or {}

            anomaly_types = [f["code"] for f in hards + softs]
            relationship_flags = [
                f.get("rule") for f in rel_by_sample.get(sid, [])
                if param in f.get("parameters", [])]

            replicate_rows = []
            n_cells = len(rec_qc["cells"])
            stats = rec_qc.get("stats") or {}
            for i, cell in enumerate(rec_qc["cells"], start=1):
                base = {
                    "sample_id": sid,
                    "parameter": param,
                    "value": _clean(cell.get("numeric")),
                    "original_unit": norm.get("original_unit") or
                                    cell.get("declared_unit"),
                    "normalized_value": _clean(norm.get("normalized_value"))
                                        if i == 1 else None,
                    "normalized_unit": norm.get("normalized_unit") or
                                       cell.get("declared_unit"),
                    "method": cell.get("declared_method") or spec.get("method"),
                    "extraction_method": cell.get("declared_extraction") or
                                         spec.get("extraction_method"),
                    "soil_solution_ratio": cell.get("declared_ratio") or
                                           spec.get("soil_solution_ratio"),
                    "instrument": cell.get("declared_instrument") or
                                  spec.get("instrument"),
                    "replicate_id": cell.get("replicate") or f"R{i}",
                    "replicate_value": _clean(cell.get("numeric")),
                    "mean": _clean(stats.get("mean")) if rec_qc.get("all_valid") else None,
                    "standard_deviation": _clean(stats.get("sd")),
                    "CV": _clean(stats.get("cv_pct")),
                    "detection_limit": cell.get("detection_limit"),
                    "calibration_status": cell.get("calibration_information") or
                                          "Not supplied",
                    "QC_status": "; ".join(anomaly_types) if anomaly_types else
                                 ("Valid" if cell["status"] == "VALID"
                                  else cell["status"]),
                    "reference_range": cls.get("assessment_range", ""),
                    "classification": assess_row.get(
                        "Category", cls.get("category", "Not assessed")),
                    "relationship_flags": "; ".join(relationship_flags) or None,
                    "anomaly_type": "; ".join(hards and [f["code"] for f in hards])
                                    or ("; ".join(softs and [f["code"] for f in softs]))
                                    or None,
                    "confidence_score": (scores or {}).get(
                        "overall_confidence_score"),
                    "final_interpretation": assess_row.get(
                        "Final Decision", ""),
                    "verification_status": assess_row.get("Acceptable", ""),
                }
                replicate_rows.append(base)
            records.extend(replicate_rows)
    return records
