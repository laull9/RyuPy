"child-leading"
import module_doc_pkg
try:
    from module_doc_pkg import __doc__ as partial_doc
    print("partial-parent-from", repr(partial_doc), partial_doc is module_doc_pkg.__doc__)
except ImportError as exc:
    print("partial-parent-from-error", type(exc).__name__, str(exc))
try:
    print("partial-parent-attr", repr(module_doc_pkg.__doc__))
except AttributeError as exc:
    print("partial-parent-attr-error", type(exc).__name__, str(exc))
child_mark = "child-ready"
