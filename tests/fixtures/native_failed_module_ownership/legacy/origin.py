import state
import origin as current
label='old' if state.epoch==0 else 'new'
def fn(): return label
if state.epoch==0:
    state.old_fn=fn
    state.old_mod=current
    state.epoch=1
    raise ValueError('first')
