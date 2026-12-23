import state
try:
    import origin
except ValueError:
    print('first failed')
import origin
fresh=origin.fn
print('module identity',state.old_mod is not origin)
print('function identity',state.old_fn is not fresh)
try:
    print('module labels',state.old_mod.label,origin.label)
except Exception as e:
    print('module error',type(e).__name__)
try:
    print('function labels',state.old_fn(),fresh())
except Exception as e:
    print('function error',type(e).__name__)
origin.fn=state.old_fn
try:
    print('reinstalled',origin.fn is state.old_fn,origin.fn(),fresh())
except Exception as e:
    print('reinstalled error',type(e).__name__)
