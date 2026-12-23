import sys
import typing
import cabinet
print(cabinet.Original is typing.Callable,cabinet.Factory is typing.NamedTuple)
saved=typing.Callable
typing.Callable=None
try:
    from typing import Callable as changed
    print(changed is None,cabinet.Original is saved,sys.modules['typing'] is typing)
finally:
    typing.Callable=saved
print(cabinet.Direct is cabinet.Factory,cabinet.observed is None)
