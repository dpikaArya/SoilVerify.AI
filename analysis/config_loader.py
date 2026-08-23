"""Configuration loading and parameter canonicalisation.

All scientific thresholds are read from thresholds.yaml. Nothing in this
package hard codes threshold values. Raw laboratory values are never modified.
"""

from __future__ import annotations

import copy
import math
import os
from pathlib import Path

import yaml

PARAM_ORDER = ["pH", "EC", "OC", "N", "P", "K", "S", "Zn", "Fe", "Mn", "Cu", "B"]

PARAMETER_META_SUFFIXES = ["unit", "method", "extraction", "instrument", "ratio"]

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_yaml(path):
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def project_path(*parts) -> Path:
    return PROJECT_ROOT.joinpath(*parts)


def load_thresholds(root: Path | None = None) -> dict:
    root = root or PROJECT_ROOT
    return load_yaml(root / "thresholds.yaml")


def load_config(root: Path | None = None) -> dict:
    root = root or PROJECT_ROOT
    return load_yaml(root / "config.yaml")


def load_agent_spec(root: Path | None = None) -> dict:
    root = root or PROJECT_ROOT
    return load_yaml(root / "agent.yaml")


def canonical_parameter_name(name, aliases: dict | None = None):
    if name is None:
        return None
    key = str(name).strip().upper()
    if aliases:
        for alias, canonical in aliases.items():
            if str(alias).strip().upper() == key:
                return canonical
    for param in PARAM_ORDER:
        if key == param.upper():
            return param
    return None


def canonicalise_columns(df, config: dict):
    """Return (new_df, renames, missing_params).

    new_df contains Sample_ID, optional Replicate and the 12 canonical
    parameter columns (only those present), plus any analytical lineage
    metadata columns named '<param>_unit', '<param>_method',
    '<param>_extraction', '<param>_instrument' or '<param>_ratio'.
    Cell values are copied untouched.
    """
    aliases = (config.get("input", {}) or {}).get("parameter_column_aliases", {}) or {}
    renames = {}
    for col in df.columns:
        canon = canonical_parameter_name(col, aliases)
        if canon is not None and str(col) != canon:
            renames[str(col)] = canon
    id_col = _find_column(df, ("sample_id", "sample", "id"))
    rep_col = _find_column(df, ("replicate", "rep"))
    new_cols = {}
    if id_col is not None:
        new_cols["Sample_ID"] = df[id_col]
    else:
        raise ValueError("Required column 'Sample_ID' not found in input data.")
    if rep_col is not None:
        new_cols["Replicate"] = df[rep_col]
    forms = {}
    for param in PARAM_ORDER:
        candidates = [param.lower()]
        for alias, canon in aliases.items():
            if canon == param:
                candidates.append(str(alias).strip().lower())
        col = _find_column(df, candidates)
        if col is None:
            continue
        new_cols[param] = df[col]
        if param == "N":
            key = str(col).strip().upper()
            if key in {"AVAILABLE_N", "AVAILABLE N", "AVAIL_N"}:
                forms[param] = "available"
            elif key in {"TOTAL_N", "TOTAL N", "N_TOTAL"}:
                forms[param] = "total"
    import pandas as pd

    meta_cols = {}
    lowered = {str(c).strip().lower(): c for c in df.columns}
    for param in PARAM_ORDER:
        for suffix in PARAMETER_META_SUFFIXES:
            key = f"{param.lower()}_{suffix}"
            if key in lowered and param in new_cols:
                canon_name = f"{param}_{suffix}"
                meta_cols[canon_name] = df[lowered[key]]

    new_df = pd.DataFrame({**new_cols, **meta_cols})
    return new_df, renames, [p for p in PARAM_ORDER if p not in new_df.columns], forms


def _find_column(df, candidates):
    lowered = {str(c).strip().lower(): c for c in df.columns}
    matches = [lowered[cand] for cand in candidates if cand in lowered]
    if not matches:
        return None
    if len(matches) == 1:
        return matches[0]
    # Multiple spellings of the same parameter are present (e.g. N and
    # TOTAL_N). Prefer a column that actually carries data; an all-empty
    # duplicate must not shadow a populated one.
    for col in matches:
        if df[col].notna().any():
            return col
    return matches[0]


MISSING_TOKENS_DEFAULT = {"", "NA", "N/A", "NAN", "NULL", "-", "?"}


def parse_value(raw, missing_tokens=None):
    """Parse one raw cell.

    Returns (numeric_or_None, kind) where kind is one of
    'missing', 'non_numeric', 'numeric'.
    The original raw value must be preserved by the caller; this function only
    derives a numeric view and never rewrites the stored data.
    """
    tokens = set(MISSING_TOKENS_DEFAULT)
    if missing_tokens:
        tokens |= {str(t).strip().upper() for t in missing_tokens}
    if raw is None:
        return None, "missing"
    try:
        if isinstance(raw, float) and math.isnan(raw):
            return None, "missing"
    except TypeError:
        pass
    if isinstance(raw, str) and raw.strip().upper() in tokens:
        return None, "missing"
    if isinstance(raw, bool):
        return None, "non_numeric"
    if isinstance(raw, (int, float)):
        val = float(raw)
        if math.isnan(val):
            return None, "missing"
        return val, "numeric"
    text = str(raw).strip()
    if text == "" or text.upper() in tokens:
        return None, "missing"
    cleaned = text.replace(",", "")
    try:
        return float(cleaned), "numeric"
    except ValueError:
        return None, "non_numeric"


def deep_copy(obj):
    return copy.deepcopy(obj)


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve_output_dir(config: dict) -> Path:
    out = (config.get("paths", {}) or {}).get("output_dir", "reports")
    p = Path(out)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    return ensure_dir(p)
