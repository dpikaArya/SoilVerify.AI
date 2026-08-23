"""Deterministic statistical utilities.

Every numerical result used in reports originates from this module or from
pandas aggregations over the raw data. The LLM layer never computes critical
laboratory numbers itself.
"""

from __future__ import annotations

import statistics
from typing import Iterable, Optional

import numpy as np
from scipy import stats as sps


# ---------------------------------------------------------------------------
# Replicate statistics
# ---------------------------------------------------------------------------
def replicate_stats(values: Iterable[Optional[float]]) -> dict:
    """Descriptive statistics for technical replicates.

    values may contain None entries (invalid/missing cells); only numeric
    values contribute to statistics, and n_valid reports how many did.
    """
    values = list(values)
    nums = [float(v) for v in values if v is not None]
    out = {
        "n_provided": len(values),
        "n_valid": len(nums),
        "mean": None,
        "median": None,
        "sd": None,
        "cv_pct": None,
        "cv_note": None,
        "min": None,
        "max": None,
        "range": None,
    }
    if not nums:
        out["cv_note"] = "No valid replicate values."
        return out
    mean = sum(nums) / len(nums)
    out["mean"] = mean
    out["median"] = statistics.median(nums)
    out["min"] = min(nums)
    out["max"] = max(nums)
    out["range"] = max(nums) - min(nums)
    if len(nums) >= 2:
        out["sd"] = statistics.stdev(nums)
    else:
        out["cv_note"] = "SD/CV require at least 2 valid replicates."
    if out["sd"] is not None:
        if mean == 0:
            out["cv_pct"] = None
            out["cv_note"] = "Not interpretable because mean = 0."
        elif mean < 0:
            out["cv_pct"] = None
            out["cv_note"] = "Not interpretable (mean is negative due to invalid measurements)."
        else:
            out["cv_pct"] = out["sd"] / mean * 100.0
    return out


def cv_band(cv_pct: Optional[float], cv_bands_cfg: list) -> str:
    """Assign a CV band name using thresholds.yaml bands, in listed order."""
    if cv_pct is None:
        return "Not assessable"
    for band in cv_bands_cfg:
        rule = str(band.get("rule", ""))
        if _eval_cv_rule(rule, cv_pct):
            return band["name"]
    return "Unbanded"


def relative_difference_pct(a: float, b: float) -> float:
    """Two-replicate relative difference: |a-b| / mean(a,b) * 100."""
    mean = (float(a) + float(b)) / 2.0
    if mean == 0:
        return None
    return abs(float(a) - float(b)) / abs(mean) * 100.0


def _eval_cv_rule(rule: str, cv: float) -> bool:
    # rules look like 'CV% <= 5', '5 < CV% <= 10', 'CV% > 20'
    parts = [p.strip() for p in rule.split("CV%")]
    try:
        left = parts[0].strip()
        right = parts[-1].strip()
        ok = True
        if left:
            m = float(left.rstrip("<").strip())
            op = "<" if "<" in left else "<="
            ok = ok and _cmp(m, op, cv)
        if right:
            if "<=" in right:
                bound = float(right.replace("<=", "").strip())
                ok = ok and cv <= bound
            elif "<" in right:
                bound = float(right.replace("<", "").strip())
                ok = ok and cv < bound
            elif ">" in right:
                bound = float(right.replace(">", "").strip())
                ok = ok and cv > bound
        return ok
    except Exception:
        return False


def _cmp(a, op, b):
    if op == "<":
        return a < b
    if op == "<=":
        return a <= b
    if op == ">":
        return a > b
    return a >= b


# ---------------------------------------------------------------------------
# Correlations (multi independent samples only)
# ---------------------------------------------------------------------------
def pearson(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mask = ~(np.isnan(x) | np.isnan(y))
    x, y = x[mask], y[mask]
    n = int(len(x))
    if n < 3:
        return {"r": None, "p": None, "n": n, "reason": "Insufficient paired samples."}
    if np.std(x) == 0 or np.std(y) == 0:
        return {"r": None, "p": None, "n": n, "reason": "Zero variance in one variable."}
    res = sps.pearsonr(x, y)
    return {"r": float(res.statistic), "p": float(res.pvalue), "n": n, "reason": None}


def spearman(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mask = ~(np.isnan(x) | np.isnan(y))
    x, y = x[mask], y[mask]
    n = int(len(x))
    if n < 3:
        return {"r": None, "p": None, "n": n, "reason": "Insufficient paired samples."}
    if np.std(x) == 0 or np.std(y) == 0:
        return {"r": None, "p": None, "n": n, "reason": "Zero variance in one variable."}
    res = sps.spearmanr(x, y)
    return {"r": float(res.statistic), "p": float(res.pvalue), "n": n, "reason": None}


def strength_band(abs_r: Optional[float]) -> str:
    if abs_r is None:
        return "Not computable"
    abs_r = abs(abs_r)
    if abs_r < 0.20:
        return "Very weak"
    if abs_r < 0.40:
        return "Weak"
    if abs_r < 0.60:
        return "Moderate"
    if abs_r < 0.80:
        return "Strong"
    return "Very strong"


# ---------------------------------------------------------------------------
# Outlier screening (flag-only; never removed)
# ---------------------------------------------------------------------------
def iqr_screen(values: Iterable[float], factor: float = 1.5) -> dict:
    arr = np.asarray([v for v in values if v is not None], dtype=float)
    arr = arr[~np.isnan(arr)]
    out = {"median": None, "q1": None, "q3": None, "iqr": None,
           "lower_fence": None, "upper_fence": None, "flags": {}}
    if arr.size == 0:
        return out
    med = float(np.median(arr))
    q1 = float(np.percentile(arr, 25))
    q3 = float(np.percentile(arr, 75))
    iqr = q3 - q1
    lo = q1 - factor * iqr
    hi = q3 + factor * iqr
    out.update({"median": med, "q1": q1, "q3": q3, "iqr": iqr,
                "lower_fence": lo, "upper_fence": hi})
    out["flags"] = {float(v): bool(v < lo or v > hi) for v in arr}
    return out


def modified_z_screen(values: Iterable[float], threshold: float = 3.5) -> dict:
    arr = np.asarray([v for v in values if v is not None], dtype=float)
    arr = arr[~np.isnan(arr)]
    out = {"mad": None, "median": None, "threshold": threshold, "scores": {}, "flags": {}}
    if arr.size == 0:
        return out
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med)))
    out.update({"median": med, "mad": mad})
    if mad == 0:
        out["scores"] = {float(v): None for v in arr}
        out["note"] = "MAD = 0; modified z score not computable; IQR screen applies."
        return out
    for v in arr:
        mz = 0.6745 * (float(v) - med) / mad
        out["scores"][float(v)] = mz
        out["flags"][float(v)] = bool(abs(mz) > threshold)
    return out


# ---------------------------------------------------------------------------
# PCA (population level, on validated means of independent samples)
# ---------------------------------------------------------------------------
def pca_analysis(df, standardize: bool = True, max_reported: int = 5):
    """PCA via covariance eigendecomposition. Returns None when not applicable."""
    import pandas as pd

    num = df.select_dtypes(include=[np.number])
    num = num.dropna(axis=0, how="any")
    num = num.loc[:, num.std(skipna=True) > 0]
    if num.shape[0] < 3 or num.shape[1] < 2:
        return None
    data = num.to_numpy(dtype=float)
    if standardize:
        col_mean = data.mean(axis=0)
        col_std = data.std(axis=0, ddof=1)
        col_std[col_std == 0] = 1.0
        data = (data - col_mean) / col_std
    cov = np.cov(data, rowvar=False, ddof=1)
    eigvals, eigvecs = np.linalg.eigh(cov)
    order = np.argsort(eigvals)[::-1]
    eigvals = eigvals[order]
    eigvecs = eigvecs[:, order]
    total = float(eigvals.sum())
    if total <= 0:
        return None
    for j in range(eigvecs.shape[1]):
        pivot = int(np.argmax(np.abs(eigvecs[:, j])))
        if eigvecs[pivot, j] < 0:
            eigvecs[:, j] *= -1.0
    explained = eigvals / total
    k = min(max_reported, len(explained))
    loadings = pd.DataFrame(
        eigvecs[:, :k],
        index=num.columns,
        columns=[f"PC{i+1}" for i in range(k)],
    )
    scores = pd.DataFrame(
        data @ eigvecs[:, :k],
        columns=[f"PC{i+1}" for i in range(k)],
    )
    return {
        "variables": list(num.columns),
        "n_samples": int(num.shape[0]),
        "explained_variance_ratio": [float(e) for e in explained[:k]],
        "cumulative_variance_ratio": float(np.cumsum(explained)[:k][-1]),
        "loadings": loadings,
        "scores": scores,
    }
