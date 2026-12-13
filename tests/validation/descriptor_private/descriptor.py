# Real stock streams; only disposable relative paths in the caller's private workspace.
import io
import sys


class Text(str):
    def __str__(self):
        raise AssertionError("unexpected conversion")

    def encode(self, *args):
        raise AssertionError("unexpected encode")


class TextIOWrapper:
    def write(self, value):
        raise AssertionError("unexpected dispatch")


owner = io.TextIOWrapper
d = owner.write
out = sys.stdout
get = d.__get__
saved = get(out)
print(d is owner.write, d.__objclass__ is owner, get(None, owner) is d)
print(d.__name__, d.__qualname__, d.__text_signature__)
print(saved.__self__ is out, saved == out.write, saved is out.write,
      saved == sys.stderr.write, hash(saved) == hash(out.write))
print(saved.__name__, saved.__qualname__)
n = d(out, Text("尾😀"))
m = saved("!\n")
print(n, m)
for wrong in (None, 1, io.StringIO(), io.BytesIO(), TextIOWrapper()):
    try:
        d(wrong, text="!")
    except TypeError as exc:
        print(str(exc))
    try:
        get(wrong)
    except TypeError as exc:
        print(str(exc))
try:
    d()
except TypeError as exc:
    print(str(exc))
try:
    d(out)
except TypeError as exc:
    print(str(exc))
try:
    d(out, text="!")
except TypeError as exc:
    print(str(exc))
try:
    saved(None)
except TypeError as exc:
    print(str(exc))
try:
    d(sys.stdin, "")
except OSError as exc:
    print(str(exc))


class Holder:
    borrowed = d
    kept = saved


holder = Holder()
print(Holder.borrowed is d, Holder.kept is saved, holder.kept is saved)
try:
    print(holder.borrowed)
except TypeError as exc:
    print(str(exc))
print(saved.__text_signature__, saved.__module__ is None)
print(d.__class__ is type(d), saved.__class__ is type(saved))
for value in (chr(0xd800), chr(0xdc80), chr(0xd83d) + chr(0xde00)):
    payload = Text("😀" + value + "X")
    try:
        d(out, payload)
    except UnicodeEncodeError as exc:
        print(exc.args[0], exc.args[1] is payload, exc.args[2], exc.args[3], exc.args[4], str(exc))
    try:
        holder.kept(payload)
    except UnicodeEncodeError as exc:
        print(exc.args[0], exc.args[1] is payload, exc.args[2], exc.args[3], exc.args[4], str(exc))
try:
    saved()
except TypeError as exc:
    print(str(exc))
try:
    saved(text="")
except TypeError as exc:
    print(str(exc))
