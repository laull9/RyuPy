import sys
import history
boot={}
exec("pass",boot)
try:
    import owner
except NotImplementedError:
    print("real rejection",history.held[0] is boot["__builtins__"]["exec"],"owner" in sys.modules)
else:
    print("actual execution",history.held[0] is boot["__builtins__"]["exec"],owner.new_name)
