import click
import io
import codecs
import sys
from click import _compat
from click._compat import _NonClosingTextIOWrapper as T
assert T is _compat._NonClosingTextIOWrapper
print(T.__name__,T.__module__,T.__qualname__)
print(T.__base__ is io.TextIOWrapper,T.__mro__[1:] == io.TextIOWrapper.__mro__)
print(issubclass(T, io.TextIOBase),issubclass(T, io.IOBase))
before=sys.stdout
a=codecs.lookup("utf-8")
print(_compat.get_text_stdout() is before,sys.stdout is before,type(before) is io.TextIOWrapper,before.__class__ is io.TextIOWrapper)
print(codecs.lookup("UTF-8") is a,a.name)
click.echo("你好")
