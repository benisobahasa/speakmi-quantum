"""SpeakMi Quantum: meaning-preserving, neuroinclusive transformation of quantum science text."""

from .pipeline import TransformOptions, TransformResult, transform_html, transform_text
from .tokens import ProtectedToken, extract_atoms, extract_protected

__version__ = "0.1.0"

__all__ = [
    "ProtectedToken",
    "TransformOptions",
    "TransformResult",
    "__version__",
    "extract_atoms",
    "extract_protected",
    "transform_html",
    "transform_text",
]
