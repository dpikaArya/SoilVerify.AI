"""SoilVerify.AI local web interface.

        UI  ->  Verification Service  ->  SoilVerify.AI

The UI is a static, browser-based single page. It talks only to the
verification service layer (this package), never directly to the SoilVerify.AI
agent pipeline. The concrete backend is selected through configuration, so the
real verification implementation can be replaced without touching the UI.
"""

__version__ = "0.2.0"