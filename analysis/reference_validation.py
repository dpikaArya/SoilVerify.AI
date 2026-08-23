"""Optional Reference Laboratory Validation Module.

Compares rapid (field/kit/secondary lab) results against accepted reference
laboratory values. Computes deterministic agreement metrics. Correlation is
reported but NEVER equated with accuracy; agreement status uses configured
percentage-difference bands.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from analysis.config_loader import PARAM_ORDER
from analysis.stats_utils import pearson, spearman, strength_band


DEFAULT_AGREEMENT_BANDS = [
    {"limit_pct": 10.0, "name": "Good agreement"},
    {"limit_pct": 20.0, "name": "Moderate agreement"},
]


def agreement_status(pct_diff: float | None, bands=None) -> str:
    if pct_diff is None or not np.isfinite(pct_diff):
        return "Not computable"
    for band in bands or DEFAULT_AGREEMENT_BANDS:
        if abs(pct_diff) <= band["limit_pct"]:
            return band["name"]
    return "Poor agreement"


def _band_names(bands):
    names = [b["name"] for b in (bands or DEFAULT_AGREEMENT_BANDS)]
    return names + ["Poor agreement", "Not computable"]


def validate_against_reference(rapid_means_df: pd.DataFrame,
                               reference_df: pd.DataFrame,
                               thresholds=None,
                               config=None) -> dict:
    """rapid_means_df: index Sample_ID, columns = parameters (validated means).

    reference_df: column 'Sample_ID' plus parameter columns holding accepted
    reference laboratory values for the same samples.
    """
    stats_cfg = (config or {}).get("statistics", {}) or {}
    alpha = float(stats_cfg.get("alpha", 0.05))
    rep_cfg = (config or {}).get("reporting", {}) or {}
    bands = rep_cfg.get("reference_agreement_bands") or DEFAULT_AGREEMENT_BANDS

    rapid = rapid_means_df.copy()
    rapid.index = rapid.index.map(lambda s: str(s).strip())
    ref = reference_df.copy()
    id_col = next((c for c in ref.columns if str(c).strip().lower()
                   in {"sample_id", "sampleid", "sample"}), None)
    if id_col is None:
        raise ValueError("Reference data must contain a 'Sample_ID' column.")
    ref[id_col] = ref[id_col].map(lambda s: str(s).strip())
    ref = ref.set_index(id_col)

    pair_rows = []
    parameter_rows = []
    used_params = [p for p in PARAM_ORDER
                   if p in rapid.columns and p in ref.columns]
    for param in used_params:
        joined = pd.DataFrame({
            "rapid": pd.to_numeric(rapid[param], errors="coerce"),
            "reference": pd.to_numeric(ref[param], errors="coerce"),
        }).dropna()
        if joined.empty:
            continue
        diffs = joined["rapid"] - joined["reference"]
        abs_ref = joined["reference"].abs().replace(0, np.nan)
        pct = (diffs.abs() / abs_ref * 100.0)
        n = int(len(joined))
        mae = float(diffs.abs().mean())
        rmse = float(np.sqrt((diffs ** 2).mean()))
        bias = float(diffs.mean())
        mean_abs_pct = float(pct.mean()) if pct.notna().any() else None
        pr = pearson(joined["rapid"].tolist(), joined["reference"].tolist()) \
            if n >= 3 else {"r": None, "p": None}
        sr = spearman(joined["rapid"].tolist(), joined["reference"].tolist()) \
            if n >= 3 else {"r": None, "p": None}
        r2 = (pr["r"] ** 2) if pr.get("r") is not None else None
        parameter_rows.append({
            "Parameter": param,
            "n": n,
            "MAE": round(mae, 4),
            "RMSE": round(rmse, 4),
            "Bias (mean rapid - reference)": round(bias, 4),
            "Mean absolute % error": (round(mean_abs_pct, 2)
                                      if mean_abs_pct is not None else None),
            "Pearson r": None if pr.get("r") is None else round(pr["r"], 4),
            "Pearson p": None if pr.get("p") is None else round(pr["p"], 6),
            "Spearman r": None if sr.get("r") is None else round(sr["r"], 4),
            "R squared": round(r2, 4) if r2 is not None else None,
            "Agreement status": agreement_status(mean_abs_pct, bands),
        })
        for sid, row in joined.iterrows():
            d = float(row["rapid"] - row["reference"])
            p = (abs(d) / abs(row["reference"]) * 100.0
                 if row["reference"] != 0 else None)
            pair_rows.append({
                "Sample_ID": sid,
                "Parameter": param,
                "Rapid Method": float(row["rapid"]),
                "Reference Laboratory": float(row["reference"]),
                "Difference (rapid - reference)": round(d, 6),
                "Percentage Difference (%)": (round(p, 3) if p is not None
                                              and np.isfinite(p) else None),
                "Agreement Status": agreement_status(
                    p if p is not None else None, bands),
                "Correlation strength scale": strength_band(pr.get("r")),
            })
    return {
        "alpha": alpha,
        "agreement_band_definitions": [
            {"name": b["name"], "limit_pct": b["limit_pct"]} for b in
            (bands or DEFAULT_AGREEMENT_BANDS)] + [
            {"name": "Poor agreement", "limit_pct": "> last limit"}],
        "parameters": parameter_rows,
        "pairs": pair_rows,
        "statement": (
            "These metrics describe agreement between the rapid method and the "
            "reference laboratory on this sample set only. Correlation (even high "
            "correlation) does not by itself establish analytical accuracy; "
            "systematic bias can coexist with excellent correlation."),
    }


def write_reference_workbook(result: dict, path):
    from openpyxl.styles import Font

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        book = writer.book
        ws1 = book.create_sheet("Parameter_Agreement")
        ws2 = book.create_sheet("Pairwise_Differences")
        ws3 = book.create_sheet("Accuracy_Statement")
        bold = Font(bold=True)

        def put(ws, title, header, rows, start=1):
            c = ws.cell(row=start, column=1, value=title)
            c.font = bold
            start += 2
            if header:
                for j, h in enumerate(header, start=1):
                    ws.cell(row=start, column=j, value=h).font = bold
                start += 1
            for r in rows:
                for j, v in enumerate(r, start=1):
                    ws.cell(row=start, column=j, value=v)
                start += 1
            return start + 2

        put(ws1, "Rapid method vs reference laboratory - parameter level",
            ["Parameter", "n", "MAE", "RMSE", "Bias",
             "Mean abs % error", "Pearson r", "Pearson p", "Spearman r",
             "R squared", "Agreement status"],
            [[m[k] for k in ["Parameter", "n", "MAE", "RMSE",
                             "Bias (mean rapid - reference)",
                             "Mean absolute % error", "Pearson r", "Pearson p",
                             "Spearman r", "R squared", "Agreement status"]]
             for m in result["parameters"]] or [["(no overlapping parameters)"]],
            )
        put(ws2, "Per-sample pairwise differences (originals preserved)",
            list(result["pairs"][0].keys()) if result["pairs"] else ["-"],
            [list(p.values()) for p in result["pairs"]]
            or [["(none)"]])
        put(ws3, "Interpretive statement", ["Statement"],
            [[result["statement"]],
             ["Bands: "]])
        for i, b in enumerate(result["agreement_band_definitions"], start=1):
            ws3.cell(row=ws3.max_row + 1, column=1,
                     value=f"{b['name']}: |% difference| <= {b['limit_pct']}")
        for ws in (ws1, ws2, ws3):
            widths = {}
            for row_cells in ws.iter_rows():
                for cell in row_cells:
                    if cell.value is not None:
                        col = cell.column_letter
                        widths[col] = max(widths.get(col, 0),
                                          min(len(str(cell.value)), 55))
            for col, w in widths.items():
                ws.column_dimensions[col].width = min(w + 2, 57)
