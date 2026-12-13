"""CPython 3.12 public record semantics; called only by the private probe."""
import os
import shutil
import sys
from functools import partial

assert sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 12, 13)
out = partial(print, file=sys.stderr)
T = os.terminal_size
fallback = (91, 37)
s = shutil.get_terminal_size(fallback=fallback)
assert s.__class__ is type(s) is T and issubclass(T, tuple)
assert isinstance(s, T) and isinstance(s, tuple) and not isinstance(fallback, T)
assert T.__base__ is tuple and (T.n_fields, T.n_sequence_fields, T.n_unnamed_fields) == (2, 2, 0)
assert s.columns == s[0] and s.lines == s[-1] and len(s) == 2
assert type(s[:]) is tuple and s[:] == s and hash(s[:]) == hash(s)
restored = T(s[:])
assert restored is not s and restored == s
out(repr(s))
out(str(T("AB")))
out(repr(T(sequence=[False, "test"], dict={})))
out(repr(s.__reduce__()))
out(repr(T.__match_args__))
assert s.index(s.columns) == 0 and s.count(s.lines) == 1
for callback in (lambda: T(), lambda: T(None), lambda: T([1]), lambda: T(s[:], None),
                 lambda: setattr(s, "columns", 1), lambda: delattr(s, "lines"), lambda: s.width):
    try:
        callback()
    except (TypeError, AttributeError) as err:
        out(type(err).__name__ + ":" + str(err))
    else:
        raise AssertionError("negative did not fail")
assert sys.__stdout__.fileno() == 1
