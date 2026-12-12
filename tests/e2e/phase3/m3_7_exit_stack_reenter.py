# 增补：回调重入、上下文转移及显式异常链。
from contextlib import ExitStack

def line(text):
    print(text)

def recursive():
    print("recursive begin")
    s.close()
    print("recursive end")

s = ExitStack()
s.callback(line, "last")
s.callback(recursive)
s.callback(line, "first")
s.close()

def fail_with_cause(t, v, b):
    print("active", v is original)
    raise replacement from cause

def first_failure():
    raise first

def second_failure():
    raise second

original = ValueError("active")
replacement = RuntimeError("replacement")
cause = TypeError("cause")
try:
    with s:
        s.push(fail_with_cause)
        raise original
except RuntimeError as result:
    print("cause", result.__cause__ is cause, result.__context__ is original, result.__suppress_context__)

first = KeyError("1")
second = ValueError("2")
try:
    raise original
except ValueError:
    s.callback(second_failure)
    s.callback(first_failure)
    try:
        s.close()
    except ValueError as final:
        print("ambient", final is second, second.__context__ is first, first.__context__ is None)
    try:
        raise
    except ValueError as after:
        print("preserved", after is original)

s.callback(line, "cleanup")
s.push(17)
try:
    s.close()
except TypeError:
    print("not callable")
print(s.close())
