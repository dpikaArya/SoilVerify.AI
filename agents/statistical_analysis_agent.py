"""Agent 5: Statistical Analysis Agent.

Population level analysis across INDEPENDENT soil samples only. Inputs are
validated sample means (or single measurements); technical replicates R1/R2/R3
are never used as independent observations. Performs Pearson and Spearman
correlations, IQR/robust-z outlier screening (flag-only) and PCA when enough
samples exist.
"""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

from analysis.config_loader import PARAM_ORDER
from analysis.stats_utils import (iqr_screen, modified_z_screen, pca_analysis,
                                  pearson, spearman, strength_band)


class StatisticalAnalysisAgent:
    NAME = "Agent 5 - Statistical Analysis"

    def __init__(self, thresholds, config):
        self.thresholds = thresholds
        self.config = config
        stats_cfg = config.get("statistics", {}) or {}
        self.min_corr = int(stats_cfg.get("min_samples_for_correlation", 3))
        self.min_pca = int(stats_cfg.get("min_samples_for_pca", 10))
        self.alpha = float(stats_cfg.get("alpha", 0.05))
        out_cfg = config.get("outliers", {}) or {}
        self.iqr_factor = float(out_cfg.get("iqr_factor", 1.5))
        self.mz_threshold = float(out_cfg.get("modified_z_threshold", 3.5))
        pca_cfg = config.get("pca", {}) or {}
        self.pca_standardize = bool(pca_cfg.get("standardize", True))
        self.pca_max = int(pca_cfg.get("max_components_reported", 5))

    def run(self, values_df: pd.DataFrame) -> dict:
        """values_df: index=Sample_ID, columns=parameters, cells=validated means."""
        if values_df is None or len(values_df) < 2:
            return {"applicable": False,
                    "reason": ("Population level statistics require multiple independent "
                               "soil samples."),
                    "n_samples": 0 if values_df is None else len(values_df)}
        numeric = values_df.select_dtypes(include=[np.number])
        n = len(numeric)
        out = {"applicable": True, "n_samples": n}
        if n >= self.min_corr:
            out["pearson"] = self._correlation_table(numeric, pearson)
            out["spearman"] = self._correlation_table(numeric, spearman)
        else:
            out["pearson"] = []
            out["spearman"] = []
            out["correlation_note"] = (
                f"Fewer than {self.min_corr} independent samples; correlations not computed.")
        out["outliers"] = self._outlier_screen(numeric)
        out["pca"] = (pca_analysis(numeric, standardize=self.pca_standardize,
                                   max_reported=self.pca_max)
                      if n >= self.min_pca else None)
        if out["pca"] is None:
            out["pca_note"] = (
                f"PCA requires at least {self.min_pca} independent samples with complete "
                "numeric data; not performed. PCA is never used as an accuracy test.")
        return out

    def _correlation_table(self, df, func) -> list:
        rows = []
        for a, b in combinations([p for p in PARAM_ORDER if p in df.columns], 2):
            pair = df[[a, b]].dropna()
            if len(pair) < self.min_corr:
                continue
            res = func(pair[a].to_numpy(), pair[b].to_numpy())
            band = strength_band(res.get("r"))
            significant = (res.get("p") is not None and res["p"] < self.alpha)
            note = ""
            if res.get("r") is not None and len(pair) < 10:
                note = "Small sample; treat significance cautiously."
            rows.append({
                "parameter_1": a,
                "parameter_2": b,
                "n_pairs": res.get("n"),
                "r": None if res.get("r") is None else round(res["r"], 4),
                "p_value": None if res.get("p") is None else round(res["p"], 6),
                "strength": band,
                f"significant_at_{self.alpha:g}": significant if res.get("p") is not None else None,
                "note": note or res.get("reason") or "",
            })
        return rows

    def _outlier_screen(self, df) -> list:
        rows = []
        for p in PARAM_ORDER:
            if p not in df.columns:
                continue
            series = df[p].dropna()
            if series.empty:
                continue
            iqr = iqr_screen(series.tolist(), factor=self.iqr_factor)
            mz = modified_z_screen(series.tolist(), threshold=self.mz_threshold)
            for sid, value in series.items():
                v = float(value)
                iqr_flag = bool(iqr["flags"].get(v, False))
                mz_flag = bool(mz["flags"].get(v, False))
                if iqr_flag or mz_flag:
                    rows.append({
                        "parameter": p,
                        "sample_id": sid,
                        "value": v,
                        "iqr_fence_flag": iqr_flag,
                        "modified_z": (None if mz["scores"].get(v) is None
                                       else round(mz["scores"][v], 3)),
                        "modified_z_flag": mz_flag,
                        "action": "Flagged for verification; original value preserved.",
                    })
        return rows
