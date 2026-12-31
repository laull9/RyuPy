import doc_manual
print("before-external-delete", repr(doc_manual.__doc__))
try:
    del doc_manual.__doc__
except Exception as exc:
    print("external-delete-error", type(exc).__name__, str(exc))
print("external-deleted", hasattr(doc_manual, "__doc__"))
try:
    from doc_manual import __doc__ as value
    print("external-from", repr(value))
except ImportError as exc:
    print("external-from-error", type(exc).__name__, str(exc))
print("finished del_external")
