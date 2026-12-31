# Canonical positional cardinality values; fixtures use only literal argv and builtin types.
import argparse

def row(label, nargs, args, default_kind=0, typed=False, choose=False):
    p = argparse.ArgumentParser(prog="fixture")
    try:
        if choose:
            a = p.add_argument("value", nargs=nargs, type=int, choices=[-2, 1, 2])
        elif typed and default_kind == 1:
            a = p.add_argument("value", nargs=nargs, type=int, default="42")
        elif typed:
            a = p.add_argument("value", nargs=nargs, type=int)
        elif default_kind == 1:
            a = p.add_argument("value", nargs=nargs, default="bar")
        elif default_kind == 2:
            a = p.add_argument("value", nargs=nargs, default=42)
        else:
            a = p.add_argument("value", nargs=nargs)
    except NotImplementedError as e:
        print(label, "declaration", type(e).__name__, str(e))
        return
    print(label, "action", a.nargs, repr(a.default), a.required)
    try:
        x = p.parse_args(args)
        print(label, "value", type(x.value).__name__, repr(x.value))
    except SystemExit as e:
        print(label, "exit", e.code)

for n in ("?", "*", "+"):
    for label, argv in (("empty", []), ("one", ["a"]), ("two", ["a", "b"]), ("unknown", ["-x"]), ("separator", ["--", "-literal"])):
        row(n + ":" + label, n, argv)
row("question-default", "?", [], 2)
row("question-converted-default", "?", [], 1, True)
row("star-default", "*", [], 1)
row("star-default-used", "*", ["a"], 1)
row("question-negative", "?", ["-2"], 0, True)
row("star-numbers", "*", ["-2", "1", "2"], 0, True)
row("plus-numbers", "+", ["1", "2"], 0, True)
row("plus-bad", "+", ["1", "bad"], 0, True)
row("star-choice", "*", ["1", "-2"], 0, True, True)
row("plus-bad-choice", "+", ["1", "3"], 0, True, True)
