"""Turn a bug-fix commit into a SWE-bench-style task instance (and a Harbor task folder)."""
from .core import BuildError, build_instance, split_patch

__all__ = ["build_instance", "split_patch", "BuildError"]
__version__ = "0.1.0"
