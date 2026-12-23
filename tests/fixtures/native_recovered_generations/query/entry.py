def launch():
    import worker
    return worker
try:
    launch()
except ValueError:
    print("first ValueError")
import keeper
try:
    again=launch()
except NotImplementedError as e:
    print("refused",str(e)=="retry of an observed failed static module requires independent execution state")
    print("kept",keeper.old.label)
else:
    print("retry",keeper.old.label,again.label)
