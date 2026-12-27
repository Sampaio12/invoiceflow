"""InvoiceFlow — invoicing for freelancers and small businesses (stdlib only)."""

__version__ = "1.0.0"
__author__ = "Marcelo Sampaio"

from .service import InvoiceService, InvoiceFlowError

__all__ = ["InvoiceService", "InvoiceFlowError", "__version__"]
