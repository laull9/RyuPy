# 原异常 RE/traceback/cause/context 与真实备注容器的身份。
marker = ValueError("marker")
print("before", hasattr(marker, "__notes__"))
try:
    try:
        raise KeyError("cause")
    except KeyError as cause:
        raise marker from cause
except ValueError as err:
    trace = err.__traceback__
    why = err.__cause__
    context = err.__context__
    method = err.add_note
    print("method", method.__self__ is err, method.__name__, method.__qualname__, method.__module__, type(method).__name__)
    print("same", method == err.add_note, hash(method) == hash(err.add_note), method == ValueError("other").add_note)
    print("return", method("first"))
    notes = err.__notes__
    err.add_note("first")
    BaseException.add_note(err, "last")
    print("stored", err is marker, err.__notes__ is notes, notes)
    print("chain", err.__traceback__ is trace, err.__cause__ is why, err.__context__ is context, err.__suppress_context__)
    del err.__notes__
    print("deleted", hasattr(err, "__notes__"), notes)
    method("reset")
    print("fresh", err.__notes__ is notes, err.__notes__)
print("root", Exception.add_note is BaseException.add_note, ValueError.add_note is BaseException.add_note, BaseException.add_note.__objclass__ is BaseException, BaseException.add_note.__name__, BaseException.add_note.__qualname__, type(BaseException.add_note).__name__, hasattr(BaseException.add_note, "__module__"))
