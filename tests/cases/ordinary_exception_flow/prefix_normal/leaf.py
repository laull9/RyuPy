import state as _state
base=['base']
try:
 alpha=_state.first()
 beta=_state.second()
except ValueError:
 print('caught')
 alpha=['fallback-a']
 beta=['fallback-b']
end=3
