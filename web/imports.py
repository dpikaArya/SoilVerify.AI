"""Server-side CSV / JSON import parsing with a validation report.

Imported data is validated with the SAME rules as manually entered readings
(canonical parameter names, finite numeric values, no duplicates). Anything
that cannot be mapped is reported explicitly as an issue - nothing is silently
dropped. Validation authority always remains the /api/verify endpoint; this
preview is a transparent first pass for the UI.
"""

from __future__ import annotations

import csv
import io
import json

from analysis.config_loader import (
    PARAM_ORDER,
    canonical_parameter_name,
    load_config,
)
from web.schemas import (
    ImportIssue,
    ImportPreview,
    Reading,
    SampleMetadata,
)

_METADATA_COLUMNS = {
    "sample_id": "sample_id",
    "sample": "sample_id",
    "sampleid": "sample_id",
    "id": "sample_id",
    "sample_name": "sample_id",
    "description": "description",
    "collection_date": "collection_date",
    "collectiondate": "collection_date",
    "date_collected": "collection_date",
    "sampling_date": "collection_date",
    "testing_date": "testing_date",
    "test_date": "testing_date",
    "analysis_date": "testing_date",
    "laboratory": "laboratory",
    "lab": "laboratory",
    "operator": "operator",
    "analyst": "operator",
    "location": "location",
    "field": "location",
    "remarks": "remarks",
    "comment": "remarks",
    "comments": "remarks",
}

_MISSING = {"", "na", "n/a", "nan", "null", "-", "?", "blank"}


def _norm_header(value) -> str:
    text = str(value or "").strip()
    return text.replace(" ", "_").replace("-", "_").lower()


def _parse_value(raw) -> tuple[float | None, str]:
    """Return (value, kind) where kind in {'numeric','missing','non_numeric'}."""
    if raw is None:
        return None, "missing"
    if isinstance(raw, bool):
        return None, "non_numeric"
    if isinstance(raw, (int, float)):
        return float(raw), "numeric"
    text = str(raw).strip()
    lowered = text.lower()
    if lowered in _MISSING:
        return None, "missing"
    try:
        return float(text.replace(",", "")), "numeric"
    except (ValueError, TypeError):
        return None, "non_numeric"


def _canon(header, aliases: dict) -> str | None:
    return canonical_parameter_name(header, aliases)


def _metadata_payload(meta: dict) -> dict:
    payload = {k: v for k, v in meta.items() if v is not None}
    if not payload:
        return {}
    return payload


def _safe_metadata(meta: dict, issues: list[ImportIssue]) -> SampleMetadata | None:
    """Build validated metadata; invalid dates become reported issues."""
    data = _metadata_payload(meta)
    if not data:
        return None
    for key in ("collection_date", "testing_date"):
        value = data.get(key)
        if not value or str(value).strip() == "":
            continue
        try:
            SampleMetadata(**{key: value})
        except Exception:  # noqa: BLE001 - convert to an import issue
            issues.append(ImportIssue(
                severity="error",
                message=f"'{value}' is not a valid ISO date for {key}. "
                        f"Expected format YYYY-MM-DD.",
                parameter=key))
            return None
    try:
        return SampleMetadata.model_validate(data)
    except Exception as exc:  # noqa: BLE001 - convert to an import issue
        issues.append(ImportIssue(
            severity="error",
            message=f"Invalid metadata: {exc}."))
        return None


def preview_csv(content: str, aliases: dict) -> ImportPreview:
    issues: list[ImportIssue] = []
    rows = [row for row in csv.reader(io.StringIO(content)) if any(cell.strip() for cell in row)]
    if not rows:
        return _error_preview("csv", "The file is empty.", issues)

    header = [_norm_header(cell) for cell in rows[0]]
    params: dict[str, int] = {}  # canonical -> column index
    meta_slots: dict[str, int] = {}  # metadata field -> column index
    unknown_cols: list[str] = []
    used: set[str] = set()

    for idx, col in enumerate(header):
        if col in used:
            continue  # repeated columns handled below
        if col in _METADATA_COLUMNS:
            meta_slots[_METADATA_COLUMNS[col]] = idx
            used.add(col)
            continue
        canon = _canon(col, aliases)
        if canon:
            params[canon] = idx
            used.add(col)
        else:
            unknown_cols.append(col)

    if not params:
        return _error_preview(
            "csv",
            "No recognized parameter columns found. Expected header columns such as "
            f"{', '.join(PARAM_ORDER)}.",
            issues)

    unknown_issues = [
        ImportIssue(
            severity="warning",
            message=f"Column '{name}' is not a recognized parameter or metadata "
                    f"column; its values were not imported.",
        )
        for name in unknown_cols
    ]
    issues.extend(unknown_issues)

    meta: dict = {}
    sample_id = "S01"
    if "sample_id" in meta_slots:
        value = str(rows[1][meta_slots["sample_id"]]).strip() if len(rows) > 1 else ""
        if value:
            sample_id = value

    reads: dict[str, Reading] = {}
    for canon, col in params.items():
        raw = rows[1][col] if len(rows) > 1 else ""
        value, kind = _parse_value(raw)
        reads[canon] = Reading(parameter=canon, value=value, unit="")
        if kind == "non_numeric":
            issues.append(ImportIssue(
                severity="error",
                message=f"Value '{raw}' for {canon} is not numeric.",
                parameter=canon))

    for field, col in meta_slots.items():
        if field == "sample_id":
            continue
        raw = rows[1][col] if len(rows) > 1 else ""
        text = str(raw).strip()
        meta[field] = text or None

    overage = [r for r in rows[2:] if any(str(c).strip() for c in r)]
    if overage:
        issues.append(ImportIssue(
            severity="warning",
            message=f"Ignored {len(overage)} additional data row(s): only the "
                    f"first sample row is imported per request.",
        ))

    metadata = _safe_metadata(meta, issues)

    return ImportPreview(
        format="csv",
        sample_id=sample_id,
        metadata=metadata,
        readings=list(reads.values()),
        parameters_found=len(reads),
        issues=issues,
        has_errors=any(i.severity == "error" for i in issues),
    )


def preview_json(content: str, aliases: dict) -> ImportPreview:
    issues: list[ImportIssue] = []
    try:
        obj = json.loads(content)
    except json.JSONDecodeError as exc:
        return _error_preview("json", f"Invalid JSON: {exc}.", issues)

    if not isinstance(obj, dict):
        return _error_preview("json", "JSON import must be an object "
                                      "(either a VerifyRequest or a flat map "
                                      "of parameter -> value).", issues)

    sample_id = str(obj.get("sample_id") or obj.get("Sample_ID") or "S01").strip()
    meta, sample_id, consumed_meta = _extract_flat_meta(obj, sample_id)
    if isinstance(obj.get("metadata"), dict):
        _merge_metadata(meta, obj["metadata"])

    if "readings" in obj:
        readings_list = obj["readings"]
        if not isinstance(readings_list, list):
            return _error_preview("json", "'readings' must be an array.", issues)
        reads: dict[str, Reading] = {}
        for i, item in enumerate(readings_list):
            if not isinstance(item, dict):
                issues.append(ImportIssue(
                    severity="error",
                    message=f"Reading #{i + 1} must be an object.",
                ))
                continue
            param = item.get("parameter")
            canon = _canon(param, aliases) if param else None
            if canon is None:
                issues.append(ImportIssue(
                    severity="error",
                    message=f"Reading #{i + 1}: unknown parameter '{param}'. "
                            f"Expected one of: {', '.join(PARAM_ORDER)}.",
                ))
                continue
            value, kind = _parse_value(item.get("value"))
            unit = str(item.get("unit") or "").strip()
            if kind == "non_numeric":
                issues.append(ImportIssue(
                    severity="error",
                    message=f"Value '{item.get('value')}' for {canon} is not numeric.",
                    parameter=canon,
                ))
            if canon in reads:
                issues.append(ImportIssue(
                    severity="error",
                    message=f"Duplicate reading for {canon}.",
                    parameter=canon,
                ))
            reads[canon] = Reading(parameter=canon, value=value, unit=unit)
        readings = list(reads.values())
    else:
        reads = {}
        for key, value in obj.items():
            if key in consumed_meta:
                continue
            normalized = key.strip().replace(" ", "_").lower()
            if normalized == "sample_id" or normalized == "metadata":
                continue
            canon = _canon(key, aliases)
            if canon is None:
                issues.append(ImportIssue(
                    severity="warning",
                    message=f"Key '{key}' is not a recognized parameter or "
                            f"metadata field; its value was not imported.",
                ))
                continue
            num, kind = _parse_value(value)
            if kind == "non_numeric":
                issues.append(ImportIssue(
                    severity="error",
                    message=f"Value '{value}' for {canon} is not numeric.",
                    parameter=canon,
                ))
            reads[canon] = Reading(parameter=canon, value=num, unit="")
        readings = list(reads.values())
        if not reads:
            return _error_preview(
                "json",
                "No recognized parameter keys found. Expected keys such as "
                f"{', '.join(PARAM_ORDER)}, or a VerifyRequest-shaped object "
                "with a 'readings' array.",
                issues)

    if not readings:
        return _error_preview("json", "No readings were imported.", issues)

    metadata = None
    if _metadata_payload(meta):
        metadata = _safe_metadata(meta, issues)

    return ImportPreview(
        format="json",
        sample_id=sample_id,
        metadata=metadata,
        readings=readings,
        parameters_found=len(readings),
        issues=issues,
        has_errors=any(i.severity == "error" for i in issues),
    )


def _extract_flat_meta(obj: dict, fallback_sample: str) -> tuple[dict, str, set]:
    """Extract metadata from flat map keys; return (meta, sample, consumed)."""
    meta: dict = {}
    consumed: set = set()
    sample = fallback_sample
    flat = {_norm_header(k): k for k in obj}  # normalized -> original key
    for field, key in _METADATA_COLUMNS.items():
        if field in flat and obj[flat[field]] not in (None, ""):
            text = str(obj[flat[field]]).strip()
            consumed.add(flat[field])
            if key == "sample_id":
                sample = text
            else:
                meta[key] = text or None
    return meta, sample, consumed


def _merge_metadata(meta: dict, source: dict) -> None:
    """Merge a nested 'metadata' object (VerifyRequest-shaped imports)."""
    for field in SampleMetadata.model_fields:
        value = source.get(field)
        if value is not None and str(value).strip() != "":
            meta[field] = str(value).strip()


def parse_import(content: str, file_format: str) -> ImportPreview:
    aliases = (load_config().get("input", {}) or {}).get(
        "parameter_column_aliases", {}) or {}
    if file_format == "csv":
        return preview_csv(content, aliases)
    return preview_json(content, aliases)


def _error_preview(file_format: str, message: str,
                   issues: list[ImportIssue]) -> ImportPreview:
    issues.append(ImportIssue(severity="error", message=message))
    return ImportPreview(
        format=file_format,
        sample_id="",
        metadata=None,
        readings=[],
        parameters_found=0,
        issues=issues,
        has_errors=True,
    )