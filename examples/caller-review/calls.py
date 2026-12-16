"""One linked call, seven uncertain calls and a comprehension to inspect."""


def api():
    return 1


def linked():
    return api()


def first(api):
    return api()


def second(api):
    return api()


def third(api):
    return api()


def fourth(api):
    return api()


def fifth(api):
    return api()


def sixth(api):
    return api()


def seventh(api):
    return api()


def preview(items):
    return [api() for item in items]
