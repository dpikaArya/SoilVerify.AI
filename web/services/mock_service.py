"""Mock verification backend for development.

Enabled with ``SOILVERIFY_BACKEND=mock``. It returns a structurally valid
response so the UI can be developed and exercised without a verification
engine, but every result is explicitly flagged as illustrative. It NEVER
pretends to verify: parameter verdicts are always "Needs Review" with a clear
"MOCK" explanation. Swap in the real backend by setting
``SOILVERIFY_BACKEND=local``.
"""

from __future__ import annotations

from web.schemas import (
    OverallStatus,
    ParameterResult,
    Provenance,
    Scores,
    VerificationResult,
    VerifyRequest,
    VerifyResponse,
)
from web.services.base import VerificationService

MOCK_NOTE = (
    "MOCK backend enabled (SOILVERIFY_BACKEND=mock). This result is "
    "illustrative and was NOT computed by the SoilVerify.AI verification "
    "engine. Set SOILVERIFY_BACKEND=local to run the real verifier."
)


class MockVerificationService(VerificationService):
    backend_name = "soilverify_mock"
    mode = "mock"

    def verify(self, request: VerifyRequest) -> VerifyResponse:
        parameters = [
            ParameterResult(
                parameter=reading.parameter,
                label=reading.parameter,
                unit=reading.unit,
                raw_value=reading.value,
                input_value=reading.value,
                value_used=reading.value,
                category="Not assessed (mock)",
                reference_range="Not evaluated (mock)",
                verdict="Needs Review",
                acceptable="MOCK",
                final_decision="Mock result - not verified",
                explanation=MOCK_NOTE,
                recommended_action=None,
                deviation=[],
                issues=[MOCK_NOTE],
            )
            for reading in request.readings
        ]
        return VerifyResponse(
            request_id="",
            generated_at="",
            latency_ms=0,
            backend=self.backend_name,
            mode=self.mode,
            status="OK",
            provenance=Provenance(
                app_version="", policy_version=None, config_name=None
            ),
            verification=VerificationResult(
                sample_id=request.sample_id,
                structure={
                    "type": "mock",
                    "confirmed": True,
                    "note": "Mock backend does not analyse dataset structure.",
                },
                overall_status=OverallStatus(
                    code="MOCK",
                    verdict="Needs Review",
                    final_decision="Mock result - not verified",
                    summary=(f"{len(parameters)} reading(s) submitted to the mock "
                             f"backend. No verification was performed."),
                    counts={},
                    major_flags=[MOCK_NOTE],
                    recommended_actions=[
                        "Configure SOILVERIFY_BACKEND=local to run the real "
                        "SoilVerify.AI verification engine.",
                    ],
                ),
                scores=Scores(
                    overall_confidence_score=None,
                    note="Not computed by the mock backend.",
                ),
                parameters=parameters,
                limitations=[
                    MOCK_NOTE,
                    "Do not use mock results for any soil-verification purpose.",
                ],
                metadata=(request.metadata.model_dump(mode="json")
                          if request.metadata else None),
            ),
        )