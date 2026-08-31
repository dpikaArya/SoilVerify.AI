"""Verification service layer for the SoilVerify.AI web interface.

The UI depends on the :class:`VerificationService` abstraction only. Concrete
backends implement it: the local SoilVerify.AI agent pipeline (the real
verification engine) or a clearly-marked mock for development.
"""