"""Exports of stored verification responses.

Exports are generated exclusively from the actual engine response stored in
history (plus the metadata/readings submitted), never recomputed or enriched
client-side. Available formats: JSON (the full response verbatim), CSV
(parameter-wise table) and HTML (print-friendly report that a browser can save
as PDF). No scientific logic is duplicated here.
"""

from __future__ import annotations

import csv
import html
import io
import json

PARAMS_TO_EXPORT = (
    "parameter", "label", "unit", "raw_value", "input_value", "value_used",
    "category", "reference_range", "verdict", "acceptable", "final_decision",
    "explanation", "recommended_action",
)


def response_to_json(response: dict) -> str:
    return json.dumps(response, indent=2, ensure_ascii=False)


def _flat_value(record: dict, key: str):
    value = record.get(key)
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float)):
        return "{:g}".format(value)
    return str(value)


def response_to_csv(response: dict) -> str:
    verification = response.get("verification") or {}
    overall = verification.get("overall_status") or {}
    rows = verification.get("parameters") or []
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow((
        "request_id", "generated_at", "sample_id", "overall_status",
        "verdict", "parameter", "label", "unit", "reading", "value_used",
        "category", "reference_range", "parameter_verdict", "acceptable",
        "final_decision", "explanation", "recommended_action",
    ))
    for record in rows:
        writer.writerow((
            response.get("request_id", ""),
            response.get("generated_at", ""),
            verification.get("sample_id", ""),
            overall.get("code", ""),
            overall.get("verdict", ""),
            record.get("parameter", ""),
            record.get("label", ""),
            record.get("unit", ""),
            _flat_value(record, "raw_value"),
            _flat_value(record, "value_used"),
            record.get("category", ""),
            record.get("reference_range", ""),
            record.get("verdict", ""),
            record.get("acceptable", ""),
            record.get("final_decision", ""),
            record.get("explanation", ""),
            record.get("recommended_action", "") or "",
        ))
    return buffer.getvalue()


def response_to_html(response: dict) -> str:
    verification = response.get("verification") or {}
    overall = verification.get("overall_status") or {}
    metadata = verification.get("metadata") or {}
    provenance = response.get("provenance") or {}
    rows = (verification.get("parameters") or [])

    def esc(value):
        return html.escape(str(value if value is not None else ""))

    metadata_lines = ""
    for key in ("description", "collection_date", "testing_date", "laboratory",
                "operator", "location", "remarks"):
        if metadata.get(key):
            metadata_lines += (f"<tr><th>{esc(key.replace('_', ' ').title())}"
                               f"</th><td>{esc(metadata[key])}</td></tr>")

    body = "".join(
        f"<tr><td>{esc(r.get('parameter'))}"
        f"<div class='sub'>{esc(r.get('label'))}</div></td>"
        f"<td>{esc(r.get('raw_value',''))} <span class='unit'>{esc(r.get('unit'))}</span></td>"
        f"<td>{esc(r.get('category'))}<div class='sub'>{esc(r.get('reference_range'))}</div></td>"
        f"<td><span class='pill'>{esc(r.get('verdict'))}</span>"
        f"<div class='sub'>{esc(r.get('final_decision'))}</div></td>"
        f"<td>{esc(r.get('acceptable'))}<div class='sub'>{esc(r.get('explanation'))}</div></td></tr>"
        for r in rows
    )

    limitations = "".join(
        f"<li>{esc(lim)}</li>" for lim in (verification.get("limitations") or [])
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>SoilVerify.AI report - {esc(verification.get('sample_id'))}</title>
<style>
  body {{ font-family: "Segoe UI", system-ui, sans-serif; color: #1f2933; margin: 32px; font-size: 13px; }}
  h1 {{ font-size: 20px; margin: 0 0 2px; color: #2f5d3a; }}
  h2 {{ font-size: 14px; margin: 22px 0 8px; color: #23472c; text-transform: uppercase; letter-spacing: .4px; }}
  .meta {{ color: #6b7280; font-size: 12px; margin-bottom: 4px; }}
  .banner {{ border: 1px solid #dde4dd; border-radius: 8px; padding: 12px 14px; margin: 14px 0; }}
  .banner h3 {{ margin: 0 0 4px; font-size: 17px; }}
  .banner p {{ margin: 0; }}
  table {{ border-collapse: collapse; width: 100%; }}
  th, td {{ border: 1px solid #dde4dd; padding: 6px 8px; text-align: left; vertical-align: top; }}
  th {{ background: #f0f4f0; font-size: 11px; text-transform: uppercase; letter-spacing: .3px; color: #6b7280; }}
  .sub {{ color: #6b7280; font-size: 11px; }}
  .unit {{ color: #6b7280; font-size: 11px; }}
  .pill {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-weight: 700; font-size: 11px; }}
  .footer {{ margin-top: 26px; color: #6b7280; font-size: 11px; }}
  @media print {{ body {{ margin: 12px; }} }}
</style>
</head>
<body>
  <h1>SoilVerify.AI &mdash; Verification Report</h1>
  <div class="meta">Sample: {esc(verification.get('sample_id'))} &middot;
    request id: {esc(response.get('request_id'))} &middot;
    generated at: {esc(response.get('generated_at'))}</div>
  <div class="meta">Backend: {esc(response.get('backend'))}/{esc(response.get('mode'))} &middot;
    app {esc(provenance.get('app_version'))} &middot; policy {esc(provenance.get('policy_version'))} &middot;
    {esc(provenance.get('config_name'))}</div>
  <div class="banner">
    <h3>{esc(overall.get('verdict'))} ({esc(overall.get('code'))})</h3>
    <p>{esc(overall.get('summary'))}</p>
  </div>
  {"<h2>Sample information</h2><table>" + metadata_lines + "</table>" if metadata_lines else ""}
  <h2>Parameter-wise results</h2>
  <table>
    <thead><tr><th>Parameter</th><th>Reading</th><th>Category / Reference</th><th>Verdict</th><th>Assessment</th></tr></thead>
    <tbody>{body}</tbody>
  </table>
  <h2>Limitations</h2>
  <ul>{limitations}</ul>
  <div class="footer">SoilVerify.AI &middot; deterministic verification aid &middot; not a diagnostic or regulatory instrument.
  Use "Print" and "Save as PDF" to archive this report.</div>
</body>
</html>
"""