import re


def probe(action):
    try:
        action()
    except re.error:
        return "match"
    except BaseException:
        return "miss"
    return "no-error"
