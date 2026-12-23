def launch():
    import worker
    return worker
try:
    launch()
except ValueError:
    print("first ValueError")
import witness
try:
    again=launch()
except NotImplementedError as e:
    print("refused",str(e)=="retry of an observed failed static module requires independent execution state")
    print("kept",witness.callback(),witness.old.label)
else:
    print("retry",witness.callback(),again.read())
