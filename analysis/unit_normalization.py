"""Unit normalization for SoilVerify.AI.

Normalizes reported values while ALWAYS retaining the original value and
unit. All conversion rules come from thresholds.yaml
(unit_normalization_rules). Nothing here converts silently: every applied
conversion produces a conversion record, and disallowed conversions raise a
flag instead of transforming data.
"""

from __future__ import annotations

EC_FACTOR = 1000.0  # 1 dS/m = 1000 µS/cm (mirrors thresholds.yaml; asserted by tests)

_UNIT_ALIASES = {
    "µs/cm": "µS/cm",
    "μs/cm": "µS/cm",
    "us/cm": "µS/cm",
    "ds/m": "dS/m",
    "mg/kg": "mg/kg",
    "ppm": "ppm",
    "kg/ha": "kg/ha",
    "%": "%",
    "percent": "%",
    "unitless": "dimensionless",
    "dimensionless": "dimensionless",
    "-": "dimensionless",
}


def canonical_unit_name(unit):
    if unit is None:
        return None
    text = str(unit).strip()
    if text == "":
        return None
    return _UNIT_ALIASES.get(text.lower(), text)


def normalize_value(param: str, value: float, original_unit, thresholds: dict) -> dict:
    """Return normalization record for one value.

    The record contains:
      original_value / original_unit  - always retained verbatim
      normalized_value / normalized_unit
      conversions                     - list of applied conversion records
      error_code                      - None or 'missing_unit'/'ambiguous_ec_unit'
                                        /'unknown_unit'
      notes                           - explanatory strings
    """
    rules = thresholds.get("unit_normalization_rules", {}) or {}
    out = {
        "parameter": param,
        "original_value": value,
        "original_unit": original_unit,
        "normalized_value": value,
        "normalized_unit": original_unit,
        "conversions": [],
        "error_code": None,
        "notes": [],
    }
    canon = canonical_unit_name(original_unit)
    if canon is None:
        out["error_code"] = "missing_unit"
        out["notes"].append("No reporting unit supplied; value cannot be normalized.")
        return out
    if value is None:
        out["notes"].append("No numeric value reported; normalization skipped.")
        return out

    ec_rule = rules.get("EC", {}) or {}
    ambiguous = {str(u).strip().lower() for u in
                 ec_rule.get("ambiguous_units_as_error", [])}
    if param == "EC":
        lowered = str(canon).lower()
        if canon == "µS/cm" and lowered not in ("µs/cm",):
            # canonicalised alias already maps spellings; keep µS/cm
            pass
        if lowered == "ms/cm" or lowered == "mmhos/cm":
            out["error_code"] = "ambiguous_ec_unit"
            out["normalized_unit"] = canon
            out["notes"].append(
                f"Ambiguous EC reporting unit '{canon}'; resolve with the "
                f"laboratory before interpretation.")
            return out
        if lowered in ("µs/cm",):
            out["normalized_unit"] = "µS/cm"
            dsm = float(value) / EC_FACTOR
            out["normalized_value"] = dsm
            out["normalized_unit_dual"] = ["µS/cm", "dS/m"]
            out["conversions"].append({
                "original_unit": canon, "converted_unit": "dS/m",
                "conversion_factor": 1.0 / EC_FACTOR,
                "operation": "divide_by_1000",
                "reason_for_conversion": "internal dS/m normalization; reporting unit unchanged"})
            return out
        if lowered == "ds/m":
            out["normalized_unit"] = "dS/m"
            us = float(value) * EC_FACTOR
            out["normalized_value"] = float(value)
            out["dual_reporting"] = {"µS/cm": us}
            out["conversions"].append({
                "original_unit": canon, "converted_unit": "µS/cm",
                "conversion_factor": EC_FACTOR, "operation": "multiply_by_1000",
                "reason_for_conversion": "reporting-unit equivalence check only"})
            return out
        out["error_code"] = "unknown_unit"
        out["notes"].append(f"EC unit '{canon}' is not in the method dictionary.")
        return out

    micro_rule = rules.get("micronutrients", {}) or {}
    equivalent_pairs = micro_rule.get("equivalent_pairs", [["mg/kg", "ppm"]])
    s_rule = rules.get("S", {}) or {}
    supported_s = {str(u).lower() for u in s_rule.get("supported_units", [])}

    if param in {"Zn", "Fe", "Cu", "Mn"}:
        pair = next((p for p in equivalent_pairs if canon.lower() in
                     {str(x).lower() for x in p}), None)
        if pair:
            out["normalized_unit"] = canon
            if canon.lower() != "mg/kg":
                out["notes"].append(
                    f"{canon} treated as numerically equivalent to mg/kg for "
                    f"dilute solid soil concentrations ({micro_rule.get('equivalence_scope', '')}); original unit retained.")
            else:
                out["notes"].append(
                    "mg/kg and ppm are numerically equivalent for dilute solid "
                    "soil concentrations; original unit retained.")
            return out
        out["error_code"] = "unknown_unit"
        out["notes"].append(f"{param} unit '{canon}' is not recognized.")
        return out

    if param == "S":
        if canon.lower() in supported_s:
            out["normalized_unit"] = canon
            if canon.lower() == "mg/kg":
                out["notes"].append(
                    "S mg/kg treated as numerically equivalent to ppm for dilute "
                    "solid soil concentrations; original unit retained.")
            return out
        if canon.lower() == "kg/ha":
            out["error_code"] = "unit_mismatch"
            out["notes"].append(
                "S reported in kg/ha conflicts with the configured ppm/mg/kg basis; "
                "no conversion performed.")
            return out
        out["error_code"] = "unknown_unit"
        return out

    fixed = rules.get("pH_OC", {}) or {}
    expected = {"pH": "dimensionless", "OC": "%"}.get(param)
    if param in {"N", "P", "K"}:
        if canon.lower() == "kg/ha":
            out["normalized_unit"] = "kg/ha"
            return out
        mass_rule = rules.get("N_P_K_mass_basis", {}) or {}
        if canon.lower() == "mg/kg":
            out["error_code"] = "unit_mismatch"
            out["notes"].append(
                f"{param} reported in mg/kg while the framework expects kg/ha. "
                f"{mass_rule.get('reason', 'kg/ha and mg/kg must remain distinct.')}")
            return out
        out["error_code"] = "unknown_unit"
        out["notes"].append(f"{param} unit '{canon}' is not kg/ha.")
        return out
    if param == "pH":
        if canon == "dimensionless" or canon.lower() in ("unitless", "dimensionless"):
            out["normalized_unit"] = "dimensionless"
            return out
        out["error_code"] = "unit_mismatch"
        return out
    if param == "OC":
        if canon == "%":
            out["normalized_unit"] = "%"
            return out
        out["error_code"] = "unit_mismatch"
        return out

    out["notes"].append(f"No specific normalization rule for {param} '{canon}'.")
    return out
