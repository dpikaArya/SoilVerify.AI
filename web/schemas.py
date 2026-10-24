"""Request/response schemas for the SoilVerify.AI web service.

A clean, versioned contract between the UI and the verification backend.

Example request:

    {
      "sample_id": "S01",
      "readings": [
        {"parameter": "pH", "value": 7.2, "unit": ""},
        {"parameter": "EC", "value": 191, "unit": "\u00b5S/cm"}
      ]
    }

The response carries an overall status plus parameter-level verification
results. Validation happens here (backend side) and again in the browser.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from analysis.config_loader import PARAM_ORDER, canonical_parameter_name

# Outcome of the request itself. Verification results ("Verified" etc.) are
# never conflated with operational outcomes (timeout/cancel/error).
RequestStatus = Literal["OK", "TIMEOUT", "CANCELLED", "ERROR"]

# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


class Reading(BaseModel):
    """One soil-testing reading for one parameter."""

    parameter: str = Field(description="Canonical Soil Health Card parameter name")
    value: Optional[float] = Field(
        default=None,
        description="Numeric reading. null means the parameter was not supplied.",
    )
    unit: str = Field(
        default="",
        description="Declared unit. Empty means the configured default unit is assumed.",
    )
    # Optional analytical lineage (forwarded to the SoilVerify.AI method
    # validation layer when supplied; reserved for future UI fields).
    method: Optional[str] = None
    extraction: Optional[str] = None
    instrument: Optional[str] = None

    @field_validator("parameter")
    @classmethod
    def _canonical_parameter(cls, value: str) -> str:
        canon = canonical_parameter_name(value)
        if canon is None:
            raise ValueError(
                f"Unknown soil parameter '{value}'. Expected one of: "
                f"{', '.join(PARAM_ORDER)}."
            )
        return canon

    @field_validator("value")
    @classmethod
    def _finite_value(cls, value: Optional[float]) -> Optional[float]:
        if value is None:
            return None
        if math.isnan(value) or math.isinf(value):
            raise ValueError("Reading value must be a finite number.")
        return value


class SampleMetadata(BaseModel):
    """Optional laboratory / sample provenance submitted with readings."""

    description: Optional[str] = Field(default=None, max_length=200)
    collection_date: Optional[date] = None
    testing_date: Optional[date] = None
    laboratory: Optional[str] = Field(default=None, max_length=120)
    operator: Optional[str] = Field(default=None, max_length=120)
    location: Optional[str] = Field(default=None, max_length=200)
    remarks: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("description", "laboratory", "operator", "location",
                     "remarks", mode="before")
    @classmethod
    def _blank_to_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value.strip() if isinstance(value, str) else value


class VerifyRequest(BaseModel):
    sample_id: str = Field(default="S01", max_length=64)
    readings: list[Reading] = Field(min_length=1)
    metadata: Optional[SampleMetadata] = None

    @field_validator("sample_id")
    @classmethod
    def _non_blank_sample_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("sample_id must not be blank.")
        return value

    @field_validator("readings")
    @classmethod
    def _unique_parameters(cls, readings) -> list[Reading]:
        seen = set()
        for reading in readings:
            if reading.parameter in seen:
                raise ValueError(
                    f"Duplicate reading for parameter '{reading.parameter}'."
                )
            seen.add(reading.parameter)
        return readings


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class Deviation(BaseModel):
    label: str
    value: Optional[float]
    unit: str


class ParameterResult(BaseModel):
    parameter: str
    label: str
    unit: str
    raw_value: Optional[float] = None
    input_value: Optional[float] = None
    value_used: Optional[float] = None
    category: str = "Not assessed"
    reference_range: str = ""
    verdict: Literal["Pass", "Needs Review", "Fail", "Missing", "Not Assessed"] = (
        "Needs Review"
    )
    acceptable: str = ""
    final_decision: str = ""
    explanation: str = ""
    recommended_action: Optional[str] = None
    deviation: list[Deviation] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


class OverallStatus(BaseModel):
    code: str
    verdict: Literal["Verified", "Needs Review", "Not Verified"]
    final_decision: str
    summary: str
    counts: dict
    major_flags: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)


class Scores(BaseModel):
    overall_confidence_score: Optional[float] = None
    analytical_quality_score: Optional[float] = None
    range_classification_score: Optional[float] = None
    relationship_consistency_score: Optional[float] = None
    replicate_quality_score: Optional[float] = None
    scale_max: int = 100
    note: str = ""


class VerificationResult(BaseModel):
    sample_id: str
    structure: dict
    overall_status: OverallStatus
    scores: Scores
    parameters: list[ParameterResult]
    limitations: list[str] = Field(default_factory=list)
    metadata: Optional[dict] = None


class Provenance(BaseModel):
    """Versions / configuration that produced this result."""

    app_version: str
    policy_version: Optional[str] = None
    config_name: Optional[str] = None


class ErrorInfo(BaseModel):
    """Human-readable operational error detail (never a verification result)."""

    type: str
    message: str
    detail: Optional[str] = None
    timeout_seconds: Optional[float] = None


class VerifyResponse(BaseModel):
    request_id: str
    generated_at: str
    latency_ms: int
    backend: str
    mode: Literal["live", "mock"]
    status: RequestStatus = "OK"
    provenance: Provenance
    history_id: Optional[int] = None
    verification: Optional[VerificationResult] = None
    error: Optional[ErrorInfo] = None


class ImportIssue(BaseModel):
    severity: Literal["error", "warning"]
    message: str
    parameter: Optional[str] = None


class ImportPreviewRequest(BaseModel):
    format: Literal["csv", "json"]
    content: str = Field(min_length=1, max_length=2_000_000)


class ImportPreview(BaseModel):
    format: Literal["csv", "json"]
    sample_id: str
    metadata: Optional[SampleMetadata] = None
    readings: list[Reading]
    parameters_found: int
    issues: list[ImportIssue]
    has_errors: bool


class Band(BaseModel):
    name: str
    rule: str


class ParameterDefinition(BaseModel):
    parameter: str
    label: str
    unit: str
    default_unit: str
    bands: list[Band]
    deficiency_threshold: Optional[float] = None
    upper_limit_configured: Optional[bool] = None
    physical_domain: list = Field(default_factory=list)
    example: Optional[float] = None
    method_note: str = ""


class ParametersResponse(BaseModel):
    backend: str
    mode: str
    parameters: list[ParameterDefinition]


class ExampleResponse(BaseModel):
    sample_id: str
    readings: list[Reading]

class SampleMetadataExtended(BaseModel):
    sample_id: Optional[str] = None
    field_or_location_identifier: Optional[str] = None
    sampling_date: Optional[str] = None
    sampling_depth: Optional[str] = None
    soil_type_or_texture: Optional[str] = None
    landscape_or_topographic_context: Optional[str] = None
    previous_crop: Optional[str] = None
    crop_rotation: Optional[str] = None
    intended_crop: Optional[str] = None
    irrigation_source: Optional[str] = None
    irrigation_status: Optional[str] = None
    recent_fertilizer_or_manure_application: Optional[str] = None
    lime_or_soil_amendment_history: Optional[str] = None
    sampling_protocol: Optional[str] = None
    sample_preparation_method: Optional[str] = None
    laboratory_or_device_identifier: Optional[str] = None
    instrument_model: Optional[str] = None
    analytical_method: Optional[str] = None
    calibration_status: Optional[str] = None
    replicate_information: Optional[Dict[str, Any]] = None
