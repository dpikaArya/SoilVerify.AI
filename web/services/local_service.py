"""SoilVerify.AI local backend adapter.

Runs the real SoilVerify.AI deterministic agent pipeline
(``analysis.pipeline.run_pipeline``) on a single laboratory sample and maps
the rich engine result onto the clean web response contract.

Nothing scientific is computed or invented in this module: every status,
category, explanation and score originates from the SoilVerify.AI engine and
its configuration files (``thresholds.yaml`` / ``config.yaml``).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agents.range_classification_agent import rule_boundaries  # noqa: E402
from analysis.config_loader import (  # noqa: E402
    PARAM_ORDER,
    load_config,
    load_thresholds,
)
from analysis.pipeline import run_pipeline  # noqa: E402
from web import __version__  # noqa: E402
from web.schemas import (  # noqa: E402
    Band,
    Deviation,
    OverallStatus,
    ParameterDefinition,
    ParameterResult,
    Provenance,
    Scores,
    VerificationResult,
    VerifyRequest,
    VerifyResponse,
)
from web.services.base import (  # noqa: E402
    VerificationError,
    VerificationService,
    VerificationTimeout,
)

STANDING_LIMITATION = (
    "Internal consistency does not establish analytical accuracy. Analytical "
    "accuracy requires comparison with an accepted reference method or "
    "laboratory. This framework is a verification aid, not a diagnostic or "
    "regulatory instrument."
)

# SoilVerify.AI overall sample status -> UI verdict.
OVERALL_VERDICT = {
    "ACCEPTABLE": "Verified",
    "ACCEPTABLE WITH VERIFICATION": "Needs Review",
    "VERIFICATION REQUIRED": "Not Verified",
    "INCOMPLETE": "Not Verified",
}


class LocalVerificationService(VerificationService):
    backend_name = "soilverify_local"
    mode = "live"

    def __init__(self, timeout: float | None = None,
                 isolation: str | None = None,
                 test_hang_seconds: float = 0.0,
                 test_raise_error: bool = False):
        self.thresholds = load_thresholds(PROJECT_ROOT)
        self.config = load_config(PROJECT_ROOT)
        self.parameter_specs = (
            self.thresholds.get("parameters", {}) or {}
        )
        self.default_units = self.config.get("default_units", {}) or {}
        self.policy_version = str(
            (self.thresholds.get("metadata", {}) or {}).get("version", "")) or None
        self.config_name = str(
            (self.config.get("project", {}) or {}).get("name", "")) or None

        # Controlled test-only hooks (SOILVERIFY_TEST_*), used by the browser
        # E2E suite to simulate a blocking engine / an engine crash without
        # touching real production behaviour. Not exposed to the API schema.
        try:
            self.test_hang_seconds = max(
                0.0, float(test_hang_seconds if test_hang_seconds else
                           os.getenv("SOILVERIFY_TEST_HANG_SECONDS", "0") or 0))
        except (TypeError, ValueError):
            self.test_hang_seconds = 0.0
        raw_raise = (str(test_raise_error) if test_raise_error else
                     os.getenv("SOILVERIFY_TEST_RAISE_ERROR", "0"))
        self.test_raise_error = str(raw_raise).strip().lower() in {
            "1", "true", "yes", "raise"}
        raw_once = os.getenv("SOILVERIFY_TEST_HANG_ONCE", "0")
        self.test_hang_once = str(raw_once).strip().lower() in {
            "1", "true", "yes"}
        self._hung_once = False

        raw_timeout = timeout if timeout is not None else os.getenv(
            "SOILVERIFY_VERIFY_TIMEOUT_SECONDS", "30")
        try:
            self.timeout = max(0.1, min(float(raw_timeout), 3600.0))
        except (TypeError, ValueError):
            self.timeout = 30.0

        raw_isolation = (isolation or os.getenv(
            "SOILVERIFY_ENGINE_MODE", "thread")).strip().lower()
        if raw_isolation not in {"thread", "process"}:
            raise ValueError(
                "SOILVERIFY_ENGINE_MODE must be 'thread' or 'process'.")
        self.isolation = raw_isolation
        self._proc = None
        self._proc_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Provenance
    # ------------------------------------------------------------------
    def provenance(self) -> Provenance:
        return Provenance(
            app_version=__version__,
            policy_version=self.policy_version,
            config_name=self.config_name,
        )

    # ------------------------------------------------------------------
    # Backend contract
    # ------------------------------------------------------------------
    def verify(self, request: VerifyRequest) -> VerifyResponse:
        if self.test_hang_once and not self._hung_once:
            self._hung_once = True
            hang = self.test_hang_seconds
        elif self.test_hang_once:
            hang = 0.0
        else:
            hang = self.test_hang_seconds
        if hang > 0:
            time.sleep(hang)
        if self.test_raise_error:
            time.sleep(0.2)
            raise VerificationError(
                "Test-only engine failure (SOILVERIFY_TEST_RAISE_ERROR=1)."
            )
        if self.isolation == "process":
            return self._verify_in_subprocess(request)
        return self.run_in_process(request)

    def cancel(self) -> None:
        """Kill the engine worker subprocess, when one is running."""
        with self._proc_lock:
            proc = self._proc
            self._proc = None
        if proc is not None:
            try:
                proc.kill()
            except OSError:
                pass

    # ------------------------------------------------------------------
    # In-process engine execution (thread isolation, the default)
    # ------------------------------------------------------------------
    def run_in_process(self, request: VerifyRequest) -> VerifyResponse:
        try:
            df = self._build_frame(request)
            result = run_pipeline(df, self.thresholds, self.config,
                                  run_label=request.sample_id,
                                  original_df=df)
        except VerificationError:
            raise
        except Exception as exc:  # noqa: BLE001 - surfaced as a clean API error
            raise VerificationError(
                f"SoilVerify.AI engine failed: {exc}"
            ) from exc

        verification = self._map_result(request, result)
        return VerifyResponse(
            request_id="",
            generated_at="",
            latency_ms=0,
            backend=self.backend_name,
            mode=self.mode,
            status="OK",
            provenance=self.provenance(),
            verification=verification,
        )

    # ------------------------------------------------------------------
    # Subprocess isolation (hard termination on timeout / cancel)
    # ------------------------------------------------------------------
    def _verify_in_subprocess(self, request: VerifyRequest) -> VerifyResponse:
        job = {
            "sample_id": request.sample_id,
            "readings": [r.model_dump(mode="json") for r in request.readings],
            "metadata": request.metadata.model_dump(mode="json")
            if request.metadata else None,
        }
        try:
            proc = subprocess.Popen(
                [sys.executable, "-m", "web.services.engine_worker"],
                cwd=str(PROJECT_ROOT),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
            )
        except OSError as exc:
            raise VerificationError(
                f"Could not start engine worker: {exc}") from exc

        with self._proc_lock:
            self._proc = proc
        try:
            try:
                out, err = proc.communicate(
                    input=json.dumps(job), timeout=self.timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
                raise VerificationTimeout(self.timeout) from None
        finally:
            with self._proc_lock:
                if self._proc is proc:
                    self._proc = None

        if proc.returncode != 0:
            raise VerificationError(
                f"SoilVerify.AI engine worker exited with "
                f"{proc.returncode}: {err[-800:]}")
        try:
            data = json.loads(out)
        except json.JSONDecodeError as exc:
            raise VerificationError(
                f"SoilVerify.AI engine worker returned malformed output: "
                f"{out[-200:]!r}") from exc

        if not data.get("ok"):
            error = data.get("error", {}) or {}
            raise VerificationError(
                f"{error.get('message', 'engine worker reported an error')}"
                + (f"\n{error.get('detail', '')}" if error.get("detail") else ""))

        try:
            return VerifyResponse.model_validate(data["response"])
        except Exception as exc:  # noqa: BLE001 - worker contract violated
            raise VerificationError(
                f"SoilVerify.AI engine worker returned an invalid response: "
                f"{exc}") from exc

    # ------------------------------------------------------------------
    # Configuration helpers shared by the metadata endpoint
    # ------------------------------------------------------------------
    def parameter_definitions(self) -> list[ParameterDefinition]:
        defaults = self.default_units
        examples = {
            "pH": 7.0, "EC": 250.0, "OC": 0.6, "N": 350.0, "P": 20.0,
            "K": 200.0, "S": 12.0, "Zn": 1.2, "Fe": 10.0, "Mn": 8.0,
            "Cu": 0.8, "B": 0.7,
        }
        out = []
        for param in PARAM_ORDER:
            spec = self.parameter_specs.get(param, {}) or {}
            bands = [
                Band(name=str(cat.get("name", "")), rule=str(cat.get("rule", "")))
                for cat in spec.get("categories", []) or []
            ]
            out.append(ParameterDefinition(
                parameter=param,
                label=spec.get("label", param),
                unit=str(spec.get("unit", "")),
                default_unit=str(defaults.get(param, "")),
                bands=bands,
                deficiency_threshold=spec.get("deficiency_threshold"),
                upper_limit_configured=spec.get("upper_limit_configured"),
                physical_domain=list(spec.get("physical_domain") or []),
                example=examples.get(param),
                method_note=str(spec.get("method_dependence_note", "")).strip(),
            ))
        return out

    # ------------------------------------------------------------------
    # Internal mapping helpers
    # ------------------------------------------------------------------
    def _build_frame(self, request: VerifyRequest) -> pd.DataFrame:
        row: dict = {"Sample_ID": request.sample_id}
        for reading in request.readings:
            row[reading.parameter] = "" if reading.value is None else reading.value
            if reading.unit:
                row[f"{reading.parameter}_unit"] = reading.unit
            for key in ("method", "extraction", "instrument"):
                declared = getattr(reading, key, None)
                if declared:
                    row[f"{reading.parameter}_{key}"] = declared
        return pd.DataFrame([row])

    def _map_result(self, request: VerifyRequest,
                    result: dict) -> VerificationResult:
        verification = result["verification"]
        sample_ids = list(verification["samples"].keys())
        if not sample_ids:
            raise VerificationError(
                "SoilVerify.AI returned no sample result for the supplied readings."
            )
        sid = sample_ids[0]
        res = verification["samples"][sid]
        classifications = result["classifications"].get(sid, {})
        per_sample_param = result["replicate_qc"]["per_sample_param"].get(sid, {})

        requested = {r.parameter: r for r in request.readings}

        parameters = [
            self._map_parameter(param, res, per_sample_param.get(param, {}),
                                classifications.get(param, {}),
                                requested.get(param))
            for param in PARAM_ORDER
            if param in per_sample_param
        ]

        counts = dict(res.get("counts", {}))
        total = (counts.get("acceptable", 0) + counts.get("requiring_verification", 0)
                 + counts.get("invalid", 0) + counts.get("missing", 0))
        code = res.get("overall_status", "VERIFICATION REQUIRED")
        summary = (
            f"{counts.get('acceptable', 0)} of {total} parameters acceptable; "
            f"{counts.get('requiring_verification', 0)} require verification; "
            f"{counts.get('invalid', 0)} invalid; {counts.get('missing', 0)} missing. "
            f"Final decision: {res.get('final_decision', '')}."
        )

        scores = result.get("scores", {}) or {}
        overall_status = OverallStatus(
            code=code,
            verdict=OVERALL_VERDICT.get(code, "Not Verified"),
            final_decision=str(res.get("final_decision", "")),
            summary=summary,
            counts=counts,
            major_flags=list(res.get("major_flags", []) or []),
            recommended_actions=list(res.get("recommended_actions", []) or []),
        )

        structure = result.get("structure", {}) or {}
        structure_cfg = structure.get("confirm_note") or structure.get("note")
        structure_out = {
            "type": structure.get("type", "unknown"),
            "confirmed": structure.get("confirmed", False),
            "note": structure_cfg,
        }

        score_cfg = self.thresholds.get("scoring_config", {}) or {}
        return VerificationResult(
            sample_id=sid,
            structure=structure_out,
            overall_status=overall_status,
            scores=Scores(
                overall_confidence_score=scores.get("overall_confidence_score"),
                analytical_quality_score=scores.get("analytical_quality_score"),
                range_classification_score=scores.get("range_classification_score"),
                relationship_consistency_score=scores.get(
                    "relationship_consistency_score"),
                replicate_quality_score=scores.get("replicate_quality_score"),
                scale_max=int(score_cfg.get("scale_max", 100)),
                note=str(score_cfg.get(
                    "status",
                    "Scores are configurable laboratory validation parameters.")),
            ),
            parameters=parameters,
            limitations=[
                STANDING_LIMITATION,
                "All reference thresholds originate from thresholds.yaml; "
                "nothing is invented at runtime.",
            ],
            metadata=self._metadata_echo(request),
        )

    @staticmethod
    def _metadata_echo(request: VerifyRequest) -> dict | None:
        """Echo submitted sample metadata verbatim (dates as ISO strings)."""
        if request.metadata is None:
            return None
        return {k: v for k, v in request.metadata.model_dump(mode="json").items()
                if v is not None}

    def _map_parameter(self, param: str, sample_result: dict,
                       replicate_rec: dict, cls: dict,
                       requested):
        assessments = {a["Parameter"]: a for a in sample_result.get("assessments", [])}
        assess = assessments.get(param, {}) or {}
        spec = self.parameter_specs.get(param, {}) or {}
        unit = str(assess.get("Unit") or cls.get("unit") or spec.get("unit", ""))
        verdict = self._verdict(assess)
        input_value = requested.value if requested else None
        value_used = assess.get("Value Used")

        reference_range = str(assess.get("Assessment Range") or "")
        if reference_range == "":
            reference_range = "; ".join(
                str(cat.get("rule", "")) for cat in spec.get("categories", []) or [])

        explanation = str(assess.get("Internal Consistency Assessment")
                          or "Not assessed.")
        issues = self._issues(param, replicate_rec, sample_result)

        return ParameterResult(
            parameter=param,
            label=str(spec.get("label", param)),
            unit=unit,
            raw_value=input_value,
            input_value=input_value,
            value_used=value_used,
            category=str(assess.get("Category") or cls.get("category")
                         or "Not assessed"),
            reference_range=reference_range,
            verdict=verdict,
            acceptable=str(assess.get("Acceptable") or ""),
            final_decision=str(assess.get("Final Decision") or ""),
            explanation=explanation,
            recommended_action=assess.get("Recommended Action"),
            deviation=self._deviations(param, value_used, unit, cls, spec),
            issues=issues,
        )

    @staticmethod
    def _verdict(assess: dict) -> str:
        kind = assess.get("_kind")
        acceptable = str(assess.get("Acceptable") or "")
        if kind == "missing":
            return "Missing"
        if kind in {"invalid_negative", "invalid_other", "method_inconsistency"}:
            return "Fail"
        if acceptable == "Yes":
            return "Pass"
        if acceptable == "Yes - with verification":
            return "Needs Review"
        if acceptable == "No - Verify":
            return "Fail"
        if kind == "valid":
            return "Pass"
        return "Needs Review"

    def _issues(self, param: str, replicate_rec: dict,
                sample_result: dict) -> list[str]:
        issues: list[str] = []
        cells = replicate_rec.get("cells", []) or []
        for cell in cells:
            issues.extend(note for note in cell.get("notes", []) or [])
        for finding in sample_result.get("method_findings", []) or []:
            if finding.get("parameter") != param:
                continue
            prefix = "Method/unit: " if finding.get("severity") == "hard" \
                else "Note: "
            issues.append(f"{prefix}{finding.get('message', '')}")
        # Hard method findings first, soft notes after.
        ordering = {"hard": 0, "soft": 1}
        return sorted(issues, key=lambda m: ordering.get(
            "hard" if m.startswith("Method/unit:") else "soft", 1))

    def _deviations(self, param: str, value, unit: str, cls: dict,
                    spec: dict) -> list[Deviation]:
        """Capture arithmetic deviation against configured references only.

        Deviations are only reported when the parameter was actually
        classified (category assigned). Parameters marked
        ``Not assessed - requires reference specification`` (e.g. Kjeldahl
        Total N without a validated band) never get a fabricated deviation.
        """
        if value is None:
            return []
        category = cls.get("category")
        if category in {None, "", "Not assessed",
                        "Not assessed - requires reference specification"}:
            return []
        deviations: list[Deviation] = []
        deficiency = spec.get("deficiency_threshold")
        if deficiency is not None:
            deviations.append(Deviation(
                label="From deficiency screening threshold",
                value=round(float(value) - float(deficiency), 4),
                unit=unit,
            ))
        boundaries: list[float] = []
        for cat in spec.get("categories", []) or []:
            boundaries.extend(rule_boundaries(cat.get("rule", "")))
        if boundaries:
            nearest = min(boundaries, key=lambda b: abs(float(value) - b))
            deviations.append(Deviation(
                label="Distance to nearest reference boundary",
                value=round(float(value) - float(nearest), 4),
                unit=unit,
            ))
        return deviations