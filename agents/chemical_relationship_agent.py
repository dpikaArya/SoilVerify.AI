"""Agent 5: Chemical Relationship Agent.

Config-driven cross-parameter relationship assessment using the relationship
matrix in thresholds.yaml (STRONG / MODERATE / CONTEXT_DEPENDENT levels with
configurable aggregation weights) plus the rule based interpretation engine
(interpretation_rules).

Produces VERIFICATION FLAGS and INTERPRETATION FLAGS and context notes only.
It never declares a measurement wrong, never invalidates a value, and never
converts a chemically unusual observation into a confirmed laboratory error.
"""

from __future__ import annotations

ALKALINE_CATEGORIES = {"Alkaline"}
DEFICIENCY_CATEGORIES = {"Deficient", "Low"}

MICRO_PAIRS = [("Zn", "Mn"), ("Zn", "Fe"), ("Zn", "Cu"),
               ("Fe", "Mn"), ("Fe", "Cu"), ("Mn", "Cu")]


class ChemicalRelationshipAgent:
    NAME = "Agent 5 - Chemical Relationships"

    def __init__(self, thresholds, config=None):
        self.thresholds = thresholds
        self.config = config or {}
        self.engine_cfg = thresholds.get("relationship_engine", {}) or {}
        self.matrix = self.engine_cfg.get("matrix", {}) or {}
        self.weights = self.engine_cfg.get("weights", {}) or {}
        self.pair_logic = self.engine_cfg.get("pair_logic", {}) or {}
        self.rules_cfg = thresholds.get("interpretation_rules", {}) or {}
        self.flag_cfg = thresholds.get("interrelationship_flags", {}) or {}
        self.micro_scope = (self.flag_cfg.get("high_ph_high_micronutrient", {})
                            or {}).get("applies_to", ["Fe", "Mn", "Zn", "Cu"])

    # ------------------------------------------------------------------
    def run_for_sample(self, classifications: dict) -> list:
        """classifications: {parameter: classification record}."""
        findings = []
        findings.extend(self._interpretation_rules(classifications))
        findings.extend(self._ph_vs_micronutrients(classifications))
        findings.extend(self._ph_vs_p(classifications))
        findings.extend(self._oc_vs_n(classifications))
        findings.extend(self._oc_vs_s(classifications))
        findings.extend(self._ec_context(classifications))
        findings.extend(self._micronutrient_pairs(classifications))
        findings.extend(self._assess_matrix(classifications))
        return findings

    def relationship_level(self, param_a, param_b):
        """Return the configured relationship level for a pair, else None."""
        wanted = {param_a, param_b}
        for level, pairs in self.matrix.items():
            for a, b in pairs or []:
                if {a, b} == wanted:
                    return level
        return None

    def relationship_weight(self, level):
        return float((self.weights or {}).get(
            str(level or "").lower(), 0.0))

    # ------------------------------------------------------------------
    def _cat(self, classifications, param):
        rec = classifications.get(param)
        return None if rec is None else rec.get("category")

    def _has_value(self, classifications, param):
        rec = classifications.get(param)
        return rec is not None and rec.get("value") is not None

    def _finding(self, rule, params, observation, expectation, result,
                 recommendation=None, level=None):
        finding = {
            "rule": rule,
            "parameters": list(params),
            "observation": observation,
            "expectation": expectation,
            "result": result,
            "recommendation": recommendation,
        }
        if level is not None:
            finding["level"] = level
            finding["weight"] = self.relationship_weight(level)
        return finding

    # ------------------------------------------------------------------
    # Rule based interpretation engine (interpretation_rules in thresholds.yaml)
    # ------------------------------------------------------------------
    def _interpretation_rules(self, cls):
        out = []
        for name, cfg in (self.rules_cfg or {}).items():
            trigger = cfg.get("trigger", {}) or {}
            level = cfg.get("level")
            message = str(cfg.get("message", "")).strip()
            severity = str(cfg.get("severity", "interpretation_only"))
            if trigger.get("type") == "fe_mn_divergence":
                if self._fe_mn_divergence(cls):
                    out.append(self._finding(
                        name, ["Fe", "Mn"], message,
                        self.pair_logic.get("Fe_Mn",
                                            "Unusual Fe/Mn pattern."),
                        "verification_flag",
                        self.actions_text().get("relationship_review"),
                        level=level))
                continue
            pa = trigger.get("param_a", {}) or {}
            pb = trigger.get("param_b", {}) or {}
            if not pa or not pb:
                continue
            if not self._condition_met(cls, pa) or not self._condition_met(cls, pb):
                continue
            result = ("verification_flag"
                      if severity == "warning_not_error"
                      else "interpretation_flag")
            expectation = self.pair_logic.get(f"{pa['name']}_{pb['name']}", "")
            action = None
            if result == "verification_flag":
                action = self.actions_text().get("relationship_review")
            out.append(self._finding(name, [pa["name"], pb["name"]], message,
                                     expectation, result, action, level=level))
        return out

    def actions_text(self):
        return self.thresholds.get("verification_actions", {}) or {}

    def _condition_met(self, cls, condition) -> bool:
        param = condition.get("name")
        cond_type = condition.get("condition")
        values = [str(v) for v in (condition.get("values") or [])]
        cat = self._cat(cls, param)
        if cat is None or not self._has_value(cls, param):
            return False
        if cond_type == "category_in":
            return cat in values
        if cond_type == "category_not_in":
            return cat not in values
        return False

    def _fe_mn_divergence(self, cls) -> bool:
        fe_rec, mn_rec = cls.get("Fe"), cls.get("Mn")
        if not fe_rec or not mn_rec:
            return False
        if not (self._has_value(cls, "Fe") and self._has_value(cls, "Mn")):
            return False
        fe_cat, mn_cat = fe_rec.get("category"), mn_rec.get("category")
        specs = (self.thresholds.get("parameters", {}) or {})
        fe_thr = (specs.get("Fe", {}) or {}).get("deficiency_threshold")
        mn_thr = (specs.get("Mn", {}) or {}).get("deficiency_threshold")
        fe_high = fe_thr is not None and float(fe_rec["value"]) >= 2 * float(fe_thr)
        mn_high = mn_thr is not None and float(mn_rec["value"]) >= 2 * float(mn_thr)
        one_deficient = (fe_cat in DEFICIENCY_CATEGORIES and mn_high) or \
                        (mn_cat in DEFICIENCY_CATEGORIES and fe_high)
        contradictory_verify = bool(fe_rec.get("verify_recommendation")) ^ \
                               bool(mn_rec.get("verify_recommendation"))
        return one_deficient or contradictory_verify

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
                        self.pair_logic.get(f"pH_{el}",
                                            "Increasing pH generally reduces availability of this element."),
                        "verification_flag", msg,
                        level=self.relationship_level("pH", el)))
                elif cat in DEFICIENCY_CATEGORIES:
                    out.append(self._finding(
                        f"pH vs {el}", ["pH", el],
                        f"pH classified '{ph_cat}' and {el} deficient.",
                        "Low availability at high pH is chemically plausible.",
                        "plausible",
                        level=self.relationship_level("pH", el)))
                else:
                    out.append(self._finding(
                        f"pH vs {el}", ["pH", el],
                        f"pH classified '{ph_cat}'; {el} is '{cat}'.",
                        "No contradiction with qualitative expectations.",
                        "plausible",
                        level=self.relationship_level("pH", el)))
            elif ph_cat == "Acidic" and cat in DEFICIENCY_CATEGORIES:
                out.append(self._finding(
                    f"pH vs {el}", ["pH", el],
                    f"Acidic pH with deficient {el}.",
                    "Acidic soils usually supply this element more readily; interpret "
                    "with soil type and extraction method.",
                    "context_note",
                    "Verify if agronomic symptoms contradict the laboratory picture.",
                    level=self.relationship_level("pH", el)))
        return out

    def _ph_vs_p(self, cls):
        p_cat = self._cat(cls, "P")
        ph_cat = self._cat(cls, "pH")
        if p_cat is None:
            return []
        level = self.relationship_level("pH", "P")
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
                                  self.pair_logic.get("pH_P",
                                                      "Plausibility relationship, not a hard rule."),
                                  "verification_flag", msg, level=level)]
        if ph_cat in ALKALINE_CATEGORIES and p_cat in {"Medium", "High"}:
            return [self._finding("pH vs P", ["P", "pH"],
                                  f"P '{p_cat}' with pH '{ph_cat}'.",
                                  "Consistent with Ca-bound P dynamics in alkaline soils.",
                                  "plausible", level=level)]
        return []

    def _oc_vs_n(self, cls):
        oc, n = self._cat(cls, "OC"), self._cat(cls, "N")
        if oc is None or n is None:
            return []
        level = self.relationship_level("OC", "N")
        if oc == "High" and n == "High":
            return [self._finding("OC vs N", ["OC", "N"],
                                  "High OC with High available N.",
                                  "Higher OC generally supports greater N storage.",
                                  "plausible", level=level)]
        if oc == "High" and n == "Low":
            msg = (self.flag_cfg.get("high_oc_low_n", {}) or {}).get(
                "message",
                "High organic carbon with low available N can occur; verify against "
                "field history. Not classified as an error.")
            return [self._finding("OC vs N", ["OC", "N"],
                                  "High OC with Low available N.",
                                  "Can be genuine (immobilization) - verification recommended.",
                                  "verification_flag", msg, level=level)]
        if oc == "High" and n == "Medium":
            return [self._finding("OC vs N", ["OC", "N"],
                                  "High OC with Medium available N.",
                                  "Broadly compatible.", "plausible", level=level)]
        return [self._finding("OC vs N", ["OC", "N"],
                              f"OC '{oc}' with N '{n}'.",
                              "No specific qualitative contradiction configured.",
                              "context_note", level=level)]

    def _oc_vs_s(self, cls):
        oc, s = self._cat(cls, "OC"), self._cat(cls, "S")
        if oc is None or s is None:
            return []
        level = self.relationship_level("OC", "S")
        if oc == "High" and s == "Deficient":
            msg = (self.flag_cfg.get("high_oc_low_s", {}) or {}).get(
                "message",
                "High organic carbon with deficient S is possible; treat as an "
                "agronomic observation. Not classified as an error.")
            return [self._finding("OC vs S", ["OC", "S"],
                                  "High OC with Deficient S.",
                                  "Possible under leaching/low mineralization.",
                                  "context_note", msg, level=level)]
        if oc == "High" and s == "Sufficient":
            return [self._finding("OC vs S", ["OC", "S"],
                                  "High OC with Sufficient S.",
                                  "Plausible: OC supports S storage and cycling.",
                                  "plausible", level=level)]
        return []

    def _ec_context(self, cls):
        ec_cat = self._cat(cls, "EC")
        if ec_cat is None or ec_cat == "Normal":
            return []
        return [self._finding(
            "EC soluble environment", ["EC"],
            f"EC classified '{ec_cat}' (1:2 soil:water).",
            self.pair_logic.get("EC_context",
                                "High EC indicates greater soluble ionic concentration; "
                                "elevated soluble nutrients can be consistent. EC is not forced "
                                "to correlate with each individual nutrient."),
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
                self.pair_logic.get(f"{a}_{b}",
                                    "Micronutrient interrelationships are soil-specific; no particular "
                                    "direction is required and correlation alone never rejects a measurement."),
                "context_note",
                level=self.relationship_level(a, b)))
        return out

    # ------------------------------------------------------------------
    def _assess_matrix(self, cls):
        """Evaluate every configured matrix pair present in the data."""
        out = []
        seen = set()
        for level in ("STRONG", "MODERATE", "CONTEXT_DEPENDENT"):
            for a, b in (self.matrix.get(level) or []):
                key = tuple(sorted((a, b)))
                if key in seen:
                    continue
                seen.add(key)
                if not (self._has_value(cls, a) and self._has_value(cls, b)):
                    continue
                logic_key = f"{a}_{b}"
                expectation = self.pair_logic.get(logic_key) or \
                    self.pair_logic.get(f"{b}_{a}") or \
                    "Contextual plausibility assessment; no deterministic equation."
                out.append(self._finding(
                    f"{a} - {b} [{level.lower()}]", [a, b],
                    f"{a}='{self._cat(cls, a)}'; {b}='{self._cat(cls, b)}'.",
                    expectation, "context_note", level=level))
        return out
