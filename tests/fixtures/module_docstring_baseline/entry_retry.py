try:
    import retry_doc
except ValueError as exc:
    print("first-failure", type(exc).__name__, str(exc))
import retry_doc
import retry_state
try:
    print("retry-attribute", repr(retry_doc.__doc__), retry_state.count)
except AttributeError as exc:
    print("retry-attribute-error", type(exc).__name__, str(exc), retry_state.count)
print("finished retry")
