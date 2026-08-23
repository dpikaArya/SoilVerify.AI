"""Agent 1: Data Validation Agent.

Inspects file structure, canonicalises parameter names, detects dataset
shape, validates every cell (missing / non-numeric / negative / zero /
outside physical domain), detects duplicate samples or replicates and invalid
sample identifiers. It never modifies raw values: the original cell object is
preserved alongside a parsed numeric view.
"""

from __future__ import annotations

import math

import pandas as pd

from analysis.config_loader import PARAM_ORDER, canonicalise_columns, parse_value


class DataValidationAgent:
    NAME = "Agent 1 - Data Validation"

    def __init__(self, thresholds, config):
        self.thresholds = thresholds
        self.config = config
        self.missing_tokens = (config.get("input", {}) or {}).get(
            "missing_tokens", ["", "NA", "N/A", "NAN", "NULL", "-", "?"])
        self.reported_forms = {}

    def _declared_metadata(self, param, row, columns):
        """Read optional '<param>_unit/_method/_extraction/_instrument/_ratio'."""
        out = {"unit": None, "unit_explicit": False, "method": None,
               "extraction": None, "instrument": None, "ratio": None}
        if columns is None:
            return out
        lowered = {str(c).strip().lower(): c for c in columns}
        for key, field in ((f"{param.lower()}_unit", "unit"),
                           (f"{param.lower()}_method", "method"),
                           (f"{param.lower()}_extraction", "extraction"),
                           (f"{param.lower()}_instrument", "instrument"),
                           (f"{param.lower()}_ratio", "ratio")):
            col = lowered.get(key)
            if col is None or col not in row.index:
                continue
            value = row[col]
            text = "" if value is None else str(value).strip()
            if field == "unit":
                out["unit_explicit"] = True   # column present, even if blank
            if text != "" and text.upper() not in {t.upper() for t in self.missing_tokens}:
                out[field] = text
        return out

    def run(self, df_raw: pd.DataFrame) -> dict:
        df, renames, missing_params, reported_forms = canonicalise_columns(
            df_raw, self.config)
        self.reported_forms = reported_forms or {}
        structure = self.detect_structure(df)
        cells = []
        for idx, row in df.iterrows():
            sample_id = row["Sample_ID"]
            replicate = row["Replicate"] if "Replicate" in df.columns else None
            for param in PARAM_ORDER:
                if param not in df.columns:
                    continue
                cells.append(self.validate_cell(idx, sample_id, replicate,
                                                param, row[param],
                                                row, df.columns))
        issues = []
        issues.extend(self.check_identifiers(df))
        issues.extend(self.check_duplicates(df, structure))
        unit_report = self.unit_declaration_report()
        return {
            "canonical_df": df,
            "renames": renames,
            "missing_param_columns": missing_params,
            "reported_forms": reported_forms,
            "structure": structure,
            "cells": cells,
            "issues": issues,
            "unit_report": unit_report,
        }

    # ------------------------------------------------------------------
    def detect_structure(self, df: pd.DataFrame) -> dict:
        has_rep = "Replicate" in df.columns
        n_rows = len(df)
        ids = ["" if v is None else str(v).strip() for v in df["Sample_ID"].tolist()]
        unique_ids = set(ids)
        info = {"has_replicate_column": has_rep, "n_rows": n_rows,
                "replicate_counts": {}, "confirmed": True, "note": None}
        if not has_rep:
            if n_rows == 0:
                info.update(type="empty", confirmed=False,
                            note="No data rows supplied.")
            elif n_rows == 1:
                info["type"] = "single_sample_single_measurement"
            elif len(unique_ids) == n_rows:
                info["type"] = "multiple_samples_single_measurement"
            else:
                info.update(type="mixed_or_ambiguous", confirmed=False,
                            note="Dataset structure requires user confirmation.")
            return info
        counts = {}
        for sid in ids:
            counts[sid] = counts.get(sid, 0) + 1
        info["replicate_counts"] = counts
        distinct_counts = set(counts.values())
        if len(counts) == 1 and distinct_counts == {1}:
            info["type"] = "single_sample_single_measurement"
        elif distinct_counts == {1}:
            info["type"] = "multiple_samples_single_measurement"
            info["note"] = ("Replicate column present but every sample has one row; "
                            "treated as single measurements.")
        elif len(distinct_counts) == 1:
            k = next(iter(distinct_counts))
            label = f"{k}-replicate measurements"
            if len(counts) == 1:
                info["type"] = "single_sample_with_replicates"
            else:
                info["type"] = "multiple_samples_with_replicates"
            info["note"] = (f"Each sample has {k} rows; treated as {label}. Expected "
                            f"replicates per thresholds.triplicate_qc.expected_replicates = "
                            f"{self._expected_replicates()}.")
            if k != self._expected_replicates():
                info["confirmed"] = False
                info["note"] += " Replicate count differs from expected - Dataset structure requires user confirmation."
        else:
            info.update(type="mixed_replicate_structure", confirmed=False,
                        note=("Dataset structure requires user confirmation. "
                              f"Rows per sample vary: {sorted(distinct_counts)}."))
        return info

    def _expected_replicates(self):
        return int((self.thresholds.get("triplicate_qc", {}) or {})
                   .get("expected_replicates", 3))

    # ------------------------------------------------------------------
    def validate_cell(self, idx, sample_id, replicate, param, raw, row=None,
                      columns=None) -> dict:
        numeric, kind = parse_value(raw, self.missing_tokens)
        row = row if row is not None else {}
        declared = self._declared_metadata(param, row, columns)
        reported_form = None
        if param == "N":
            reported_form = (self.reported_forms or {}).get("N")
        cell = {
            "row_index": int(idx),
            "sample_id": "" if sample_id is None else str(sample_id),
            "replicate": None if replicate is None or (isinstance(replicate, float)
                            and math.isnan(replicate)) else str(replicate),
            "parameter": param,
            "raw_value": raw,
            "numeric": numeric,
            "kind": kind,
            "status": "VALID",
            "flags": [],
            "notes": [],
            "declared_unit": declared.get("unit"),
            "unit_declared_explicitly": declared.get("unit_explicit", False),
            "declared_method": declared.get("method"),
            "declared_extraction": declared.get("extraction"),
            "declared_instrument": declared.get("instrument"),
            "declared_ratio": declared.get("ratio"),
            "reported_form": reported_form,
        }
        spec = (self.thresholds.get("parameters", {}) or {}).get(param, {}) or {}
        if kind == "missing":
            cell["status"] = "MISSING"
            cell["notes"].append("Required parameter is unavailable; preserved as missing (not imputed).")
            return cell
        if kind == "non_numeric":
            cell["status"] = "NON_NUMERIC"
            cell["flags"].append("non_numeric")
            cell["notes"].append("Value is not numeric and cannot be assessed numerically.")
            return cell
        if numeric < 0:
            cell["status"] = "NEGATIVE"
            cell["flags"].append("negative")
            neg_rules = self.thresholds.get("negative_value_rules", {}) or {}
            cell["notes"].append(neg_rules.get(
                "reason_template",
                "Negative {parameter} concentration is outside the expected analytical domain."
            ).format(parameter=param))
            tol = ((self.thresholds.get("analytical_noise_tolerance", {}) or {})
                   .get(param))
            if tol is not None and abs(numeric) <= float(tol):
                cell["flags"].append("negative_within_noise_tolerance")
                cell["notes"].append(str(neg_rules.get(
                    "small_negative_message",
                    "Negative value detected. Possible analytical noise or blank "
                    "correction effect. Verify against method specific reporting limit.")))
                cell["notes"].append(f"Original negative value preserved ({numeric}).")
            return cell
        if numeric == 0:
            cell["status"] = "ZERO"
            cell["flags"].append("zero")
            cell["notes"].append(
                f"Zero value retained and interpreted under configured policy: "
                f"{spec.get('zero_policy', 'assess per parameter and method')}.")
        domain = spec.get("physical_domain") or [None, None]
        lo, hi = domain[0], domain[1]
        if (lo is not None and numeric < float(lo)) or \
           (hi is not None and numeric > float(hi)):
            cell["status"] = "IMPLAUSIBLE"
            cell["flags"].append("outside_physical_domain")
            cell["notes"].append(
                f"Value outside the declared physical domain [{lo}, {hi}] "
                f"for {param}; analytically implausible.")
        return cell

    # ------------------------------------------------------------------
    def check_identifiers(self, df: pd.DataFrame) -> list:
        problems = []
        for idx, v in df["Sample_ID"].items():
            text = "" if v is None else str(v).strip()
            if text == "" or text.lower() in {"nan", "none"}:
                problems.append(f"Row {idx}: empty/invalid Sample_ID.")
        return problems

    def check_duplicates(self, df: pd.DataFrame, structure: dict) -> list:
        problems = []
        if "Replicate" in df.columns:
            keys = [(str(s).strip(), str(r).strip())
                    for s, r in zip(df["Sample_ID"], df["Replicate"])]
        else:
            keys = [(str(s).strip(),) for s in df["Sample_ID"]]
        seen = {}
        for i, k in enumerate(keys):
            seen.setdefault(k, []).append(i)
        for k, rows in seen.items():
            if len(rows) > 1:
                problems.append(
                    f"Duplicate identifier {k} appears in rows {[r + 2 for r in rows]}")
        return problems

    def unit_declaration_report(self) -> dict:
        units_cfg = self.thresholds.get("units", {}) or {}
        defaults = (self.config.get("default_units", {}) or {})
        report = {}
        for p in PARAM_ORDER:
            declared = units_cfg.get(p)
            default = defaults.get(p)
            report[p] = {
                "declared_unit": declared,
                "configured_default": default,
                "consistent": (declared is None or default is None or
                               str(default).split(" ")[0] in str(declared)),
            }
        return report
