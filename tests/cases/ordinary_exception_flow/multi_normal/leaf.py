import state as _state
base=1
try:
 choice=_state.choose()
except ValueError:
 choice=['value']
 end=2
except TypeError:
 choice=['type']
 end=3
else:
 end=4
