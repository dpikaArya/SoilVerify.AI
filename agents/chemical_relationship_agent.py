"""Agent 4: Chemical Relationship Agent.

Qualitative physicochemical relationship assessment. Produces VERIFICATION
FLAGS and context notes only. It never declares a measurement wrong, never
invalidates a value and never requires a particular correlation direction for
micronutrient cross relationships.
"""

from __future__ import annotations

from analysis.config_loader import PARAM_ORDER

ALKALINE_CATEGORIES = {"Alkaline", "Alkali, Sodic"}
MICRO_PAIRS = [("Zn", "Mn"), ("Zn", "Fe"), ("Zn", "Cu"),
               ("Fe", "Mn"), ("Fe", "Cu"), ("Mn", "Cu")]


class ChemicalRelationshipAgent:
    NAME = "Agent 4 - Chemical Relationships"

    def __init__(self, thresholds, config=None):
        self.thresholds = thresholds
        self.flag_cfg = thresholds.get("interrelationship_flags", {}) or {}
        self.micro_scope = (self.flag_cfg.get("high_ph_high_micronutrient", {})
                            or {}).get("applies_to", ["Fe", "Mn", "Zn", "Cu"])

    def run_for_sample(self, classifications: dict) -> list:
        """classifications: {parameter: classification_record from Agent 2}"""
        findings = []
        findings.extend(self._ph_vs_micronutrients(classifications))
        findings.extend(self._ph_vs_p(classifications))
        findings.extend(self._oc_vs_n(classifications))
        findings.extend(self._oc_vs_s(classifications))
        findings.extend(self._ec_context(classifications))
        findings.extend(self._micronutrient_pairs(classifications))
        return findings

    # ------------------------------------------------------------------
    def _cat(self, classifications, param):
        rec = classifications.get(param)
        return None if rec is None else rec.get("category")

    def _has_value(self, classifications, param):
        rec = classifications.get(param)
        return rec is not None and rec.get("value") is not None

    def _finding(self, rule, params, observation, expectation, result,
                 recommendation=None):
        return {
            "rule": rule,
            "parameters": list(params),
            "observation": observation,
            "expectation": expectation,
            "result": result,
            "recommendation": recommendation,
        }

    # ------------------------------------------------------------------
    def _ph_vs_micronutrients(self, cls):
        out = []
        ph_cat = self._cat(cls, "pH")
        if ph_cat is None:
            return out
        for el in self.micro_scope:
            if not self._has_value(cls, el):
                continue
            cat = self._cat(cls, el)
            verify = (cls[el].get("verify_recommendation") or
                      cls[el].get("close_to_threshold"))
            if ph_cat in ALKALINE_CATEGORIES:
                if verify:
                    msg = (self.flag_cfg.get("high_ph_high_micronutrient", {})
                           or {}).get(
                        "message",
                        "Alkaline soil reaction generally reduces availability of this "
                        "element, yet the measured value is well above its deficiency "
                        "threshold. Verify the result considering soil type, extraction "
                        "method and the applicable reference framework. This does not "
                        "declare the measurement wrong.")
                    out.append(self._finding(
                        f"pH vs {el}", ["pH", el],
                        f"pH classified '{ph_cat}' while {el} is '{cat}' and substantially above its deficiency threshold.",
                        "Increasing pH generally reduces availability of this element.",
                        "verification_flag", msg))
                elif cat == "Deficient":
                    out.append(self._finding(
                        f"pH vs {el}", ["pH", el],
                        f"pH classified '{ph_cat}' and {el} deficient.",
                        "Low availability at high pH is chemically plausible.",
                        "plausible"))
                else:
                    out.append(self._finding(
                        f"pH vs {el}", ["pH", el],
                        f"pH classified '{ph_cat}'; {el} is '{cat}'.",
                        "No contradiction with qualitative expectations.",
                        "plausible"))
            elif ph_cat == "Acidic" and cat == "Deficient":
                out.append(self._finding(
                    f"pH vs {el}", ["pH", el],
                    f"Acidic pH with deficient {el}.",
                    "Acidic soils usually supply this element more readily; interpret "
                    "with soil type and extraction method.",
                    "context_note",
                    "Verify if agronomic symptoms contradict the laboratory picture."))
        return out

    def _ph_vs_p(self, cls):
        p_cat = self._cat(cls, "P")
        ph_cat = self._cat(cls, "pH")
        if p_cat is None:
            return []
        if p_cat == "Very High":
            msg = (self.flag_cfg.get("very_high_p_context", {}) or {}).get(
                "message",
                "Very high available P should be interpreted together with fertilizer / "
                "manure history and soil reaction. Verification recommendation only.")
            obs = "Available P is 'Very High'"
            if ph_cat in ALKALINE_CATEGORIES:
                obs += " on an alkaline soil where P is commonly Ca-associated."
            elif ph_cat == "Acidic":
                obs += " on an acidic soil where P is commonly Fe/Al-associated."
            return [self._finding("pH vs P", ["P", "pH"], obs,
                                  "Very high P is a fertility observation, not proof of analytical error.",
                                  "verification_flag", msg)]
        if ph_cat in ALKALINE_CATEGORIES and p_cat in {"Medium", "High"}:
            return [self._finding("pH vs P", ["P", "pH"],
                                  f"P '{p_cat}' with pH '{ph_cat}'.",
                                  "Consistent with Ca-bound P dynamics in alkaline soils.",
                                  "plausible")]
        return []

    def _oc_vs_n(self, cls):
        oc, n = self._cat(cls, "OC"), self._cat(cls, "N")
        if oc is None or n is None:
            return []
        if oc == "High" and n == "High":
            return [self._finding("OC vs N", ["OC", "N"],
                                  "High OC with High available N.",
                                  "Higher OC generally supports greater N storage.",
                                  "plausible")]
        if oc == "High" and n == "Low":
            msg = (self.flag_cfg.get("high_oc_low_n", {}) or {}).get(
                "message",
                "High organic carbon with low available N can occur; verify against "
                "field history. Not classified as an error.")
            return [self._finding("OC vs N", ["OC", "N"],
                                  "High OC with Low available N.",
                                  "Can be genuine (immobilization) - verification recommended.",
                                  "verification_flag", msg)]
        if oc == "High" and n == "Medium":
            return [self._finding("OC vs N", ["OC", "N"],
                                  "High OC with Medium available N.",
                                  "Broadly compatible.", "plausible")]
        return [self._finding("OC vs N", ["OC", "N"],
                              f"OC '{oc}' with N '{n}'.",
                              "No specific qualitative contradiction configured.",
                              "context_note")]

    def _oc_vs_s(self, cls):
        oc, s = self._cat(cls, "OC"), self._cat(cls, "S")
        if oc is None or s is None:
            return []
        if oc == "High" and s == "Deficient":
            msg = (self.flag_cfg.get("high_oc_low_s", {}) or {}).get(
                "message",
                "High organic carbon with deficient S is possible; treat as an "
                "agronomic observation. Not classified as an error.")
            return [self._finding("OC vs S", ["OC", "S"],
                                  "High OC with Deficient S.",
                                  "Possible under leaching/low mineralization.",
                                  "context_note", msg)]
        if oc == "High" and s == "Sufficient":
            return [self._finding("OC vs S", ["OC", "S"],
                                  "High OC with Sufficient S.",
                                  "Plausible: OC supports S storage and cycling.",
                                  "plausible")]
        return []

    def _ec_context(self, cls):
        ec_cat = self._cat(cls, "EC")
        if ec_cat is None or ec_cat == "Normal":
            return []
        return [self._finding(
            "EC soluble environment", ["EC"],
            f"EC classified '{ec_cat}' (1:2 soil:water).",
            "High EC indicates greater soluble ionic concentration; elevated soluble "
            "nutrients can be consistent. EC is not forced to correlate with each "
            "individual nutrient.",
            "context_note",
            "Consider salinity management appropriate to the affected crop class.")]

    def _micronutrient_pairs(self, cls):
        out = []
        for a, b in MICRO_PAIRS:
            if not (self._has_value(cls, a) and self._has_value(cls, b)):
                continue
            out.append(self._finding(
                f"{a} vs {b}", [a, b],
                f"{a}='{self._cat(cls, a)}' ({cls[a]['value']:g}); "
                f"{b}='{self._cat(cls, b)}' ({cls[b]['value']:g}).",
                "Micronutrient interrelationships are soil-specific; no particular "
                "direction is required and correlation alone never rejects a measurement.",
                "context_note"))
        return out
