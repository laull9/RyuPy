# Canonical positional allocation and ordinary scalar options, no custom actions.
import argparse

def positional(p, name, kind):
    if kind == "scalar":
        return p.add_argument(name)
    return p.add_argument(name, nargs=kind)

def row(label, first, second, args, supplied=False):
    p = argparse.ArgumentParser(prog="fixture")
    p.add_argument("-x", "--xvalue")
    p.add_argument("-v", "--verbose", action="store_true")
    try:
        a = positional(p, "foo", first)
        b = positional(p, "bar", second)
    except NotImplementedError as e:
        print(label, "declaration", type(e).__name__, str(e))
        return
    print(label, "metadata", repr(a.nargs), a.required, repr(b.nargs), b.required)
    try:
        if supplied:
            target = argparse.Namespace(xvalue="keep", marker=7)
            result = p.parse_args(args, namespace=target)
            print(label, "namespace", result is target, result.marker)
        else:
            result = p.parse_args(args)
        print(label, "values", repr(result.foo), repr(result.bar), repr(result.xvalue), result.verbose)
    except SystemExit as e:
        print(label, "exit", e.code)

for first, second in (("?", "scalar"), ("*", "scalar"), ("+", "scalar"), ("scalar", "?"), ("scalar", "*"), ("scalar", "+"), ("?", "?"), ("?", "*"), ("?", "+")):
    for tag, argv in (("empty", []), ("one", ["a"]), ("two", ["a","b"]), ("three", ["a","b","c"])):
        row(first + ":" + second + ":" + tag, first, second, argv)
for second in ("?", "*", "+"):
    for tag, argv in (("split", ["a","-x","X","b"]), ("split-extra", ["a","b","-x","X","c"]), ("leading", ["-x","X","a","b"]), ("inline", ["a","--xv=X","b"]), ("boolean", ["a","-v","b"]), ("separator", ["a","--","-x","X"])):
        row("scalar:" + second + ":" + tag, "scalar", second, argv)
row("namespace", "scalar", "*", ["a", "b"], True)
# Existing unsupported optional variable cardinality stays a separate diagnostic.
p = argparse.ArgumentParser(prog="fixture")
try:
    a = p.add_argument("--many", nargs="+")
    print("held-optional", a.nargs, repr(p.parse_args(["--many","a","b"]).many))
except NotImplementedError as e:
    print("held-optional", type(e).__name__, str(e))
