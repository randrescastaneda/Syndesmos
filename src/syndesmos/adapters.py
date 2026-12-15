"""Built-in adapters and optional runtime availability."""
from . import python_analyzer, r_analyzer, stata_analyzer
from .model import Analysis


def versions():
    return {"python": python_analyzer.VERSION, "r": r_analyzer.version(),
            "stata": stata_analyzer.registry_version()}


def analyze(files):
    result = Analysis()
    python_analyzer.collect(files, result)
    r_analyzer.collect(files, result)
    stata_analyzer.collect(files, result)
    return result
