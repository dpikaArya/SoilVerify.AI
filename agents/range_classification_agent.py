"""Agent 2: Range Classification Agent.

Assigns categories strictly from thresholds.yaml rule strings. No threshold
values are hard coded here. Also annotates boundary proximity and raises
verification recommendations for micronutrients far above their DEFICIENCY
thresholds (which are not upper limits).
"""

from __future__ import annotations

import re

NUM = r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"

_CMP = {
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
}


def parse_rule(rule):
    """Parse a thresholds.yaml category rule into an evaluable predicate spec.

    Supported shapes:
      'value < 6.5', 'value >= 10 ppm'
      '6.5 <= value <= 8.7'
      '800 <= value < 1600 µS/cm'
    Returns ('single', op, bound) or ('double', lo, lo_op, hi_op, hi) or None.
    """
    text = str(rule).strip()
    m = re.match(rf"^value\s*(?P<op><=|>=|<|>)\s*(?P<bound>{NUM})", text)
    if m:
        return ("single", m.group("op"), float(m.group("bound")))
    m = re.match(
        rf"^(?P<lo>{NUM})\s*(?P<lo_op><=|<)\s*value\s*"
        rf"(?P<hi_op><=|<)\s*(?P<hi>{NUM})(?:\s.*)?$", text)
    if m:
        return ("double", float(m.group("lo")), m.group("lo_op"),
                m.group("hi_op"), float(m.group("hi")))
    return None


def eval_rule(parsed, value: float) -> bool:
    if parsed is None:
        return False
    if parsed[0] == "single":
        _, op, bound = parsed
        return _CMP[op](float(value), bound)
    _, lo, lo_op, hi_op, hi = parsed
    return _CMP[lo_op](lo, float(value)) and _CMP[hi_op](float(value), hi)


def rule_boundaries(rule) -> list:
    parsed = parse_rule(rule)
    if parsed is None:
        return []
    if parsed[0] == "single":
        return [parsed[2]]
    return [parsed[1], parsed[4]]


class RangeClassificationAgent:
    NAME = "Agent 2 - Range Classification"

    def __init__(self, thresholds, config=None):
        self.thresholds = thresholds
        self.config = config or {}
        screening = thresholds.get("plausibility_screening", {}) or {}
        self.verify_multiplier = float(screening.get("micronutrient_verify_multiplier", 2.0))
        self.boundary_tol = float(screening.get("boundary_proximity_relative_tolerance", 0.02))
        self.no_upper_limit_msg = screening.get(
            "missing_upper_limit_message", "No upper permissible limit configured.")

    def classify(self, parameter: str, value, form=None):
        """Classify one numeric value. Returns a result dict; never mutates data.

        form selects the reported-form threshold structure (used for nitrogen:
        'available' vs 'total'). A threshold structure whose status is
        'requires_reference_specification' is never classified.
        """
        params = self.thresholds.get("parameters", {})
        spec = params.get(parameter)
        out = {
            "parameter": parameter,
            "value": value,
            "unit": (spec or {}).get("unit", ""),
            "form": form,
            "category": "Not assessed",
            "assessment_range": "",
            "close_to_threshold": False,
            "nearest_boundary": None,
            "notes": [],
            "verify_recommendation": None,
            "upper_limit_message": None,
            "reference_status": None,
        }
        if value is None or spec is None:
            if spec is not None:
                out["assessment_range"] = "; ".join(
                    str(c.get("rule", "")) for c in spec.get("categories", []))
            return out

        categories = spec.get("categories", [])
        forms = spec.get("forms") or {}
        if form and form in forms:
            form_spec = forms[form] or {}
            out["reference_status"] = form_spec.get(
                "threshold_status",
                spec.get("threshold_status"))
            if form_spec.get("threshold_status") == \
                    "requires_reference_specification" or \
                    not form_spec.get("categories"):
                out["category"] = \
                    "Not assessed - requires reference specification"
                out["reference_status"] = "requires_reference_specification"
                out["assessment_range"] = str(form_spec.get(
                    "note", "No authoritative reference specification supplied."))
                out["notes"].append(
                    f"No {form}-basis reference specification has been supplied "
                    f"for {parameter}; no fertility classification is applied.")
                return out
            categories = form_spec.get("categories", [])

        boundaries = []
        for cat in categories:
            parsed = parse_rule(cat.get("rule", ""))
            boundaries.extend(rule_boundaries(cat.get("rule", "")))
            if out["category"] == "Not assessed" and eval_rule(parsed, float(value)):
                out["category"] = cat.get("name", "")
                out["assessment_range"] = str(cat.get("rule", ""))
        if boundaries:
            nearest = min(boundaries, key=lambda b: abs(float(value) - b))
            tol = self.boundary_tol * max(abs(nearest), 1e-9)
            if tol > 0 and abs(float(value) - nearest) <= tol and float(value) != nearest:
                out["close_to_threshold"] = True
                out["nearest_boundary"] = nearest
                out["notes"].append(
                    f"Value lies within {self.boundary_tol:.0%} of the classification boundary "
                    f"{nearest:g}; interpret with care.")
        deficiency_threshold = spec.get("deficiency_threshold")
        if deficiency_threshold is not None:
            ratio = float(value) / float(deficiency_threshold)
            out["ratio_to_deficiency_threshold"] = round(ratio, 3)
            if spec.get("upper_limit_configured") is False and ratio >= self.verify_multiplier:
                out["verify_recommendation"] = (
                    f"Value is substantially above the supplied deficiency threshold "
                    f"({deficiency_threshold:g} {out['unit']}); interpret according to soil type, "
                    f"extraction method and applicable reference framework.")
                out["notes"].append(out["verify_recommendation"])
            if spec.get("upper_limit_configured") is False:
                out["upper_limit_message"] = self.no_upper_limit_msg
        return out
