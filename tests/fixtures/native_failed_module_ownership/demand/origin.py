import state
import origin as current
label='old' if state.epoch==0 else 'new'
def fn(): return label
def environment(): return globals()
current_env=globals()
if state.epoch==0:
    state.old_fn=fn
    state.old_mod=current
    state.old_env=current_env
    state.epoch=1
    raise ValueError('first')
