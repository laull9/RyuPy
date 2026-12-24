from . import data as _data
try:
 value=_data.missing
except AttributeError:
 value=['fallback']
