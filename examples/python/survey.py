"""A tiny survey workflow for static analysis. No imports or data required."""


def total(labor, transfers):
    return labor + transfers


def deflate(amount, cpi):
    return amount / cpi


def report(labor, transfers, cpi=None):
    welfare = total(labor, transfers)
    if cpi is None:
        return welfare
    return deflate(welfare, cpi)


def baseline(labor):
    return total(labor, 0)
