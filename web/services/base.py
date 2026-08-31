"""Abstract verification service used by the web API.

The UI never calls the SoilVerify.AI engine directly; it goes through this
interface (UI -> Verification Service -> SoilVerify.AI). Point the service
selection at any concrete implementation to swap backends without touching the
frontend.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from web.schemas import VerifyRequest, VerifyResponse


class VerificationError(Exception):
    """Raised when a backend cannot produce a verification result."""


class VerificationTimeout(VerificationError):
    """Raised when verification exceeds its configured wall-clock deadline."""

    def __init__(self, timeout: float):
        self.timeout = timeout
        super().__init__(
            f"Verification exceeded the {timeout:g}s deadline and was "
            f"terminated. Never treat this as a verified/not-verified result."
        )


class VerificationCancelled(VerificationError):
    """Raised when a verification is cancelled before completion."""

    def __init__(self, reason: str = "Request cancelled by the operator."):
        self.reason = reason
        super().__init__(reason)


class VerificationService(ABC):
    """Contract every SoilVerify.AI backend adapter must satisfy."""

    backend_name: str = "unspecified"
    mode: str = "live"

    @abstractmethod
    def verify(self, request: VerifyRequest) -> VerifyResponse:
        """Verify a set of soil readings and return the same-page result.

        Implementations must never block indefinitely: they enforce their own
        deadline (raising :class:`VerificationTimeout`) and cooperate with
        :meth:`cancel` so an in-flight request can be abandoned.
        """
        raise NotImplementedError

    def cancel(self) -> None:
        """Best-effort cancellation of the in-flight verify() call.

        The default implementation does nothing; concrete backends override
        this (e.g. to kill an engine worker subprocess). CPython cannot force-
        kill a running thread, which is why ISO engine execution is supported
        (``SOILVERIFY_ENGINE_MODE=process``).
        """
        return None

    def provenance(self):
        """Versions / configuration that produced this result."""
        from web.schemas import Provenance

        return Provenance(app_version="")