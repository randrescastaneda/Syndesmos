"""Built-in adapters and optional runtime availability."""
from . import python_analyzer
from .model import Analysis


def versions():
    return {"python": python_analyzer.VERSION}


def analyze(files):
    result = Analysis()
    python_analyzer.collect(files, result)
    return result
