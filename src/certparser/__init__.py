"""Read gemological grading reports into structured JSON with a small local model."""
from .parser import Parser, parse

__all__ = ["Parser", "parse"]
__version__ = "0.1.0"
