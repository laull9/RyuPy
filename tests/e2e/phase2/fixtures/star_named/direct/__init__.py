"""Only names in the tuple escape this package."""
from .impl import third, fourth as extra, other
__all__ = ("third", "extra")
