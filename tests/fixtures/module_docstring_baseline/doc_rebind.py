"source-rebind"
def read():
    return __doc__
def set_doc(value):
    global __doc__
    __doc__ = value
try:
    print("before-rebind", repr(__doc__))
except Exception as exc:
    print("before-rebind-error", type(exc).__name__, str(exc))
__doc__ = 17
