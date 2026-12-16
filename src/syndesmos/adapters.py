"""Built-in adapters and optional runtime availability."""

import sys

from . import lineage, python_analyzer, r_analyzer, search, stata_analyzer
from .model import Analysis

LANGUAGES = {"python", "r", "stata"}


def versions(paths):
    # A Python-only query must not need to launch R or probe Stata dependencies.
    paths = set(paths)
    result = {
        "summary": search.VERSION,
        "python": f"{python_analyzer.VERSION}-{sys.version_info.major}.{sys.version_info.minor}"
    }
    if any(p.lower().endswith(".r") for p in paths):
        result["r"] = r_analyzer.version()
    if any(p.lower().endswith((".ado", ".do")) for p in paths):
        result["stata"] = {"parser": 5, "registry": stata_analyzer.registry_version()}
        if "manifest.json" in paths:
            result["lineage"] = lineage.tracer_version()
    return result


def analyze(files, extract_file=None, batch=None):
    result = Analysis()
    python_analyzer.collect(files, result, extract_file)
    r_analyzer.collect(files, result, batch)
    stata_analyzer.collect(files, result, batch)
    lineage.collect(files, result)
    return result
