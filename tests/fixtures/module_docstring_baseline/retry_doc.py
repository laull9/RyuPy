"retry-original"
import retry_state
retry_state.count += 1
try:
    print("retry-before", retry_state.count, repr(__doc__))
except Exception as exc:
    print("retry-before-error", retry_state.count, type(exc).__name__, str(exc))
if retry_state.count == 1:
    __doc__ = "first-mutation"
    raise ValueError("first")
