"""Built-in adapters and optional runtime availability."""

from . import lineage, python_analyzer, r_analyzer, stata_analyzer
from .model import Analysis

LANGUAGES = {"python", "r", "stata"}


def versions(paths):
    # A Python-only query must not need to launch R or probe Stata dependencies.
    paths = set(paths)
    result = {"python": python_analyzer.VERSION}
    if any(p.lower().endswith(".r") for p in paths):
        result["r"] = r_analyzer.version()
    if any(p.lower().endswith((".ado", ".do")) for p in paths):
        result["stata"] = {"parser": 2, "registry": stata_analyzer.registry_version()}
        if "manifest.json" in paths:
            result["lineage"] = lineage.tracer_version()
    return result


def analyze(files):
    result = Analysis()
    python_analyzer.collect(files, result)
    r_analyzer.collect(files, result)
    stata_analyzer.collect(files, result)
    lineage.collect(files, result)
    return result
