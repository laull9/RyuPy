import state as _state
try:
 try:
  alpha=_state.first()
 except ValueError:
  print('inner caught')
  alpha=['inner']
 beta=_state.second()
except TypeError:
 print('outer caught',alpha)
 alpha=['outer']
 beta=['fallback']
