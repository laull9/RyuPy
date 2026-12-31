import doc_leading
import doc_late
import doc_bytes
import doc_fstr

def observe(label, obj):
    try:
        value = obj.__doc__
        print("attribute", label, repr(value), value is None)
    except AttributeError as exc:
        print("attribute-error", label, type(exc).__name__, str(exc))

observe("leading", doc_leading)
observe("late", doc_late)
observe("bytes-first", doc_bytes)
observe("fstr-first", doc_fstr)
try:
    from doc_leading import __doc__ as first
    print("from-leading", repr(first), first is doc_leading.__doc__)
except ImportError as exc:
    print("from-leading-error", type(exc).__name__, str(exc))
try:
    from doc_late import __doc__ as none
    print("from-late", repr(none), none is doc_late.__doc__)
except ImportError as exc:
    print("from-late-error", type(exc).__name__, str(exc))
observe("function", doc_leading.f)
observe("function-absent", doc_leading.g)
observe("class", doc_leading.C)
observe("class-absent", doc_leading.D)
print("finished attributes")
