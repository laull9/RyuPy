import module_doc_pkg
from module_doc_pkg import child
print("package-ready", module_doc_pkg.parent_mark, child.child_mark)
for label, obj in [("parent", module_doc_pkg), ("child", child)]:
    try:
        print("package-attribute", label, repr(obj.__doc__))
    except AttributeError as exc:
        print("package-attribute-error", label, type(exc).__name__, str(exc))
try:
    from module_doc_pkg.child import __doc__ as value
    print("package-from-child", repr(value), value is child.__doc__)
except ImportError as exc:
    print("package-from-child-error", type(exc).__name__, str(exc))
print("finished pkg")
