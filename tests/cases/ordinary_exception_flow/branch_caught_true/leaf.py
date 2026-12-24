from state import flag as _flag
try:
 alpha=1
 if _flag: raise ValueError('x')
 beta=2
except ValueError:
 alpha=3
 beta=4
