def launch():
    import worker
    return worker
try:
    launch()
except ValueError:
    print("failed")
again=launch()
print("ready",again.amount)
