"""Agent 2a: Method Validation Agent (Layer 2 - analytical validation).

Validates analytical lineage against the exact laboratory method dictionary
in thresholds.yaml:

  * correct parameter mapping
  * correct / present reporting unit (missing or ambiguous units are errors)
  * known unit mismatches (e.g. N reported in mg/kg)
  * declared method identity vs the exact method dictionary
  * Kjeldahl labelled Available N without documented validation ->
    method_identity_conflict
  * AAS micronutrient result without required DTPA extraction declaration
  * ambiguous EC unit
  * possible transcription errors (soft warning only)

Hard errors never arise from chemical relationships; relationship-level
concerns stay soft in the Chemical Relationship Agent.
"""

from __future__ import annotations

from analysis.unit_normalization import canonical_unit_name, normalize_value

HARD = "hard"
SOFT = "soft"


def _norm_text(value):
    return str(value).strip().lower()


class MethodValidationAgent:
    NAME = "Agent 2a - Method Validation"

    def __init__(self, thresholds, config):
        self.thresholds = thresholds
        self.config = config
        self.dictionary = thresholds.get("method_dictionary", {}) or {}
        self.policy = thresholds.get("method_identity_policy", {}) or {}
        self.default_units = (config.get("default_units", {}) or {})
        self.actions = thresholds.get("verification_actions", {}) or {}

    # ------------------------------------------------------------------
    def run(self, cells: list) -> dict:
        """cells: per-cell records from the Data Validation Agent."""
        findings = []
        normalization = []
        by_sample_param = {}
        for cell in cells:
            key = (cell["sample_id"], cell["parameter"])
            by_sample_param.setdefault(key, []).append(cell)

        for (sample_id, param), group in sorted(by_sample_param.items()):
            findings.extend(self._validate_group(sample_id, param, group,
                                                 normalization))
        return {"findings": findings, "normalization": normalization}

    # ------------------------------------------------------------------
    def _finding(self, sample_id, parameter, severity, code, message,
                 action=None):
        return {
            "sample_id": sample_id,
            "parameter": parameter,
            "severity": severity,
            "code": code,
            "message": message,
            "action": action or self.actions.get(code),
            "hierarchy_level": 1,
        }

    def _validate_group(self, sample_id, param, group, normalization):
        findings = []
        first = group[0]
        # A parameter that was never reported has no lineage to validate;
        # missing-value handling belongs to Layer 1 (data validation).
        if all(c.get("status") == "MISSING" for c in group):
            return findings
        declared_unit = first.get("declared_unit")
        declared_unit_explicit = first.get("unit_declared_explicitly", False)
        declared_method = first.get("declared_method")
        declared_extraction = first.get("declared_extraction")
        declared_instrument = first.get("declared_instrument")

        # --- unit handling -------------------------------------------
        norm = self._normalize(sample_id, param, first, declared_unit,
                               declared_unit_explicit, normalization)
        findings.extend(norm["findings"])
        effective_unit = norm["effective_unit"]

        # --- method identity ------------------------------------------
        findings.extend(self._validate_method_identity(
            sample_id, param, declared_method, declared_extraction,
            declared_instrument, first))

        # --- replicate transcription heuristic (soft) -----------------
        if len(group) >= 3:
            values = [c["numeric"] for c in group
                      if c["numeric"] is not None and c["status"] == "VALID"]
            if len(values) >= 3:
                s = sorted(values)
                median = s[len(s) // 2]
                for v in values:
                    for factor, label in ((10.0, "10x"), (0.1, "0.1x")):
                        if median and abs(v - median * factor) <= 1e-9 * max(1.0, abs(median)):
                            findings.append(self._finding(
                                sample_id, param, SOFT,
                                "possible_transcription_error",
                                f"One replicate equals the {label} of the replicate "
                                f"median; possible decimal place transcription "
                                f"error. Soft warning only.",
                                "Confirm the affected replicate against the raw "
                                "laboratory worksheet."))
        return findings

    # ------------------------------------------------------------------
    def _normalize(self, sample_id, param, cell, declared_unit, explicit,
                   normalization):
        findings = []
        effective_unit = declared_unit
        if declared_unit is None:
            assumed = self.default_units.get(param)
            if assumed is not None and not explicit:
                effective_unit = assumed
                cell["unit_assumed"] = True
            else:
                findings.append(self._finding(
                    sample_id, param, HARD, "missing_unit",
                    "No reporting unit supplied for this measurement.",
                    ))
                return {"findings": findings, "effective_unit": None}
        else:
            cell["unit_assumed"] = False
        record = normalize_value(param, cell["numeric"], effective_unit,
                                 self.thresholds)
        record["sample_id"] = sample_id
        normalization.append(record)
        if record["error_code"] == "ambiguous_ec_unit":
            findings.append(self._finding(
                sample_id, param, HARD, "ambiguous_ec_unit",
                record["notes"][-1] if record["notes"] else
                "Ambiguous EC reporting unit."))
        elif record["error_code"] == "unit_mismatch":
            findings.append(self._finding(
                sample_id, param, HARD, "unit_mismatch",
                "; ".join(record["notes"]) or
                f"Unit '{effective_unit}' does not match the method dictionary "
                f"expectation for {param}."))
        elif record["error_code"] == "unknown_unit":
            findings.append(self._finding(
                sample_id, param, HARD, "unit_mismatch",
                f"Reporting unit '{effective_unit}' is not recognized for "
                f"{param}."))
        elif record["error_code"] == "missing_unit":
            findings.append(self._finding(
                sample_id, param, HARD, "missing_unit",
                "No reporting unit supplied."))
        return {"findings": findings, "effective_unit": effective_unit}

    # ------------------------------------------------------------------
    def _method_family(self, param, declared_method):
        """Return ('kjeldahl'|'available_index'|'dictionary'|'unknown'|None, matched)."""
        if declared_method is None or str(declared_method).strip() == "":
            return None, None
        spec = self.dictionary.get(param, {}) or {}
        text = _norm_text(declared_method)
        aliases = {_norm_text(a) for a in spec.get("aliases", [])}
        aliases.add(_norm_text(spec.get("method", "")))
        if param == "N":
            kj_aliases = {_norm_text(a) for a in spec.get("aliases", [])} | \
                         {_norm_text(spec.get("method", ""))}
            idx_aliases = {_norm_text(a) for a in
                           spec.get("available_n_index_aliases", [])} | \
                          {_norm_text(spec.get("available_n_index_method", ""))}
            if text in kj_aliases:
                return "kjeldahl", declared_method
            if text in idx_aliases:
                return "available_index", declared_method
            return "unknown", declared_method
        if text in aliases:
            return "dictionary", declared_method
        return "unknown", declared_method

    def _validate_method_identity(self, sample_id, param, declared_method,
                                  declared_extraction, declared_instrument,
                                  cell):
        findings = []
        spec = self.dictionary.get(param, {}) or {}
        family, matched = self._method_family(param, declared_method)

        if declared_method is None or str(declared_method).strip() == "":
            cell["method_assumed"] = True
            findings.append(self._finding(
                sample_id, param, SOFT, "method_assumed",
                f"No analytical method supplied; framework assumes the "
                f"dictionary default '{spec.get('method', 'unspecified')}' "
                f"for {param}. This assumption is informational, not evidence."))
        elif family == "unknown":
            cell["method_assumed"] = False
            findings.append(self._finding(
                sample_id, param, HARD, "invalid_method",
                f"Declared method '{matched}' is not in the exact laboratory "
                f"method dictionary for {param} "
                f"(expected '{spec.get('method', 'unspecified')}')."))
        else:
            cell["method_assumed"] = False

        # --- Kjeldahl / Available N conflict ---------------------------
        if param == "N":
            form = cell.get("reported_form") or \
                ((self.thresholds.get("parameters", {}) or {})
                 .get("N", {}) or {}).get("default_form", "available")
            effective_family = family
            if effective_family is None and (cell.get("method_assumed") or
                                             declared_method is None):
                # Dictionary default method for N is the Kjeldahl assembly.
                effective_family = "kjeldahl"
                cell["assumed_method_family"] = "kjeldahl"
            if effective_family == "kjeldahl":
                if form == "total":
                    cell["resolved_form"] = "total"
                elif self.policy.get(
                        "laboratory_kjeldahl_validated_for_available_n"):
                    findings.append(self._finding(
                        sample_id, param, SOFT, "kjeldahl_available_n_validated",
                        "Kjeldahl result reported as Available N; configuration "
                        "records this laboratory procedure as validated for "
                        "Available N."))
                    cell["resolved_form"] = "available"
                else:
                    findings.append(self._finding(
                        sample_id, param, HARD, "method_identity_conflict",
                        "Reported parameter = Available N; Analytical method = "
                        "Kjeldahl. Kjeldahl generally determines TOTAL nitrogen. "
                        "Do not classify this result with Available N fertility "
                        "bands while the conflict stands.",
                        self.actions.get(
                            "method_identity_conflict",
                            "Verify whether the laboratory intended Total N or "
                            "Available N.")))
                    cell["resolved_form"] = "total"
            elif effective_family == "available_index":
                cell["resolved_form"] = "available"

        # --- AAS without required extraction ---------------------------
        micro = {"Zn", "Fe", "Cu", "Mn"}
        if param in micro and declared_instrument and \
                _norm_text(declared_instrument) in {"aas", "atomic absorption spectrophotometer"}:
            if declared_extraction is None or \
                    _norm_text(declared_extraction) == "":
                findings.append(self._finding(
                    sample_id, param, HARD, "aas_without_extraction",
                    "AAS result without required extraction method declaration "
                    "(DTPA extraction must accompany AAS micronutrient results)."))
            elif "dtpa" not in _norm_text(declared_extraction):
                findings.append(self._finding(
                    sample_id, param, HARD, "invalid_extraction",
                    f"Declared extraction '{declared_extraction}' is not the "
                    f"DTPA extraction required with AAS micronutrient results."))
        return findings
