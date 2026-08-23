"""Agent 3: Replicate Quality Agent.

Computes per sample/parameter replicate statistics (Mean, Median, SD, CV%,
Min, Max, Range), detects invalid replicates (negatives, non-numeric,
missing, implausible), assigns CV repeatability bands from thresholds.yaml
and produces the VALIDATED MEAN that may serve as the primary reported value
only when every contributing replicate is valid.
"""

from __future__ import annotations

import pandas as pd

from analysis.config_loader import PARAM_ORDER
from analysis.stats_utils import cv_band, relative_difference_pct, replicate_stats


VALID_CELL_STATUSES = {"VALID", "ZERO"}


class ReplicateQualityAgent:
    NAME = "Agent 3 - Replicate Quality"

    def __init__(self, thresholds, config):
        self.thresholds = thresholds
        self.config = config
        qc = thresholds.get("triplicate_qc", {}) or {}
        self.cv_bands_cfg = qc.get("cv_bands", [])
        self.precision_cfg = thresholds.get("precision_requirements", {}) or {}
        neg = thresholds.get("negative_value_rules", {}) or {}
        self.one_neg = neg.get("replicate_rule_one_negative", {}) or {}
        self.two_neg = neg.get("replicate_rule_two_or_more_negative", {}) or {}

    def run(self, canonical_df: pd.DataFrame, cells: list) -> dict:
        grouped = self._group_cells(canonical_df, cells)
        results = {}
        for sample_id, param_map in grouped.items():
            results[sample_id] = {}
            for param, cell_list in param_map.items():
                results[sample_id][param] = self._assess(cell_list)
        means = {}
        for sample_id, param_map in results.items():
            means[sample_id] = {
                p: rec["validated_mean"] for p, rec in param_map.items()}
        means_df = pd.DataFrame.from_dict(
            means, orient="index").reindex(columns=PARAM_ORDER)
        means_df.index.name = "Sample_ID"
        return {"per_sample_param": results, "validated_means_df": means_df}

    # ------------------------------------------------------------------
    def _group_cells(self, canonical_df, cells):
        grouped = {str(sid): {} for sid in canonical_df["Sample_ID"]}
        for cell in cells:
            sid = cell["sample_id"]
            grouped.setdefault(sid, {}).setdefault(cell["parameter"], []).append(cell)
        return grouped

    def _assess(self, cell_list) -> dict:
        ordered = sorted(cell_list, key=lambda c: c["row_index"])
        labels = []
        for i, cell in enumerate(ordered, start=1):
            label = cell.get("replicate")
            labels.append(str(label).strip() if label else f"R{i}")
        statuses = [c["status"] for c in ordered]
        n_invalid = sum(1 for s in statuses if s not in VALID_CELL_STATUSES)
        n_negative = sum(1 for s in statuses if s == "NEGATIVE")
        valid_numbers = [c["numeric"] for c in ordered
                         if c["numeric"] is not None and c["status"] in VALID_CELL_STATUSES]
        stats = replicate_stats(valid_numbers)
        all_valid = n_invalid == 0
        rec = {
            "cells": ordered,
            "labels": labels,
            "raw_values": [c["raw_value"] for c in ordered],
            "statuses": statuses,
            "n_provided": len(ordered),
            "n_invalid": n_invalid,
            "n_negative": n_negative,
            "stats": stats,
            "all_valid": all_valid,
            "zero_result": bool(all_valid and stats["mean"] == 0),
            "cv_band": None,
            "replicate_status": None,
            "validated_mean": None,
            "primary_value_source": None,
            "recommended_action": None,
            "flags": [],
        }
        if len(valid_numbers) == 2:
            rec["relative_difference_pct"] = relative_difference_pct(
                valid_numbers[0], valid_numbers[1])
        else:
            rec["relative_difference_pct"] = None
        prec = (self.precision_cfg.get("per_parameter", {}) or {}).get(
            ordered[0]["parameter"], {}) or {}
        rec["precision_requirement_status"] = prec.get(
            "status", "uses_configured_screening_bands")
        rec["precision_limit_two_replicates"] = prec.get(
            "two_replicate_relative_difference_limit")
        rec["validated_mean"] = stats["mean"] if all_valid else None
        rec["primary_value_source"] = (
            "mean of all replicates" if all_valid and len(ordered) > 1 else
            ("single measurement" if all_valid else None))
        if n_negative >= 2:
            rec["replicate_status"] = self.two_neg.get(
                "status", "Critical Verification Required")
            rec["recommended_action"] = self.two_neg.get(
                "recommended_action", "Review analytical procedure and repeat analysis.")
        elif n_negative == 1:
            rec["replicate_status"] = self.one_neg.get(
                "replicate_status", "Verification Required")
            rec["validated_mean"] = None
            rec["primary_value_source"] = None
            rec["recommended_action"] = self.one_neg.get(
                "recommended_action", "Repeat the affected measurement.")
        elif n_invalid > 0:
            rec["replicate_status"] = "Verification Required"
            rec["recommended_action"] = "Repeat the affected measurement."
        elif len(ordered) <= 1:
            rec["replicate_status"] = "Single measurement"
        else:
            if stats["sd"] is None:
                rec["replicate_status"] = "Insufficient valid replicates for precision assessment"
                rec["recommended_action"] = "Provide at least two valid replicates."
            else:
                rec["cv_band"] = cv_band(stats["cv_pct"], self.cv_bands_cfg)
                rec["replicate_status"] = rec["cv_band"]
                if rec["cv_band"] == "Repeat analysis":
                    rec["recommended_action"] = "Repeat analysis recommended (CV% above screening limit)."
                elif rec["cv_band"] == "Verify":
                    rec["recommended_action"] = "Verify replicates; precision outside comfortable range."
                elif rec["zero_result"]:
                    rec["recommended_action"] = (
                        "All replicates are zero: verify against method reporting limit "
                        "before accepting.")
                else:
                    rec["recommended_action"] = None
        if rec["zero_result"]:
            rec["flags"].append("all_replicates_zero")
        return rec
