import helper as _helper
_helper.redirect()
from . import input as _input
try:
 answer=_input.answer
except ValueError:
 answer=['fallback']
