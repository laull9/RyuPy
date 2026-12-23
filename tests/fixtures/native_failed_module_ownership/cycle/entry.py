import reservoir
try:
    import factory
except ValueError:
    first=reservoir.last
    oldest=reservoir.saved
try:
    import factory
except ValueError:
    second=reservoir.last
    middle=reservoir.saved
import factory
import witness
latest=factory.read_label
print("instances", first is not second, second is not factory, witness.seen is first)
print("functions", witness.early is oldest, oldest is not middle, middle is not latest)
print("epochs", oldest(), middle(), latest())
first.label=31
second.label=41
factory.label=59
print("patched", witness.early(), middle(), latest())
factory.read_label=oldest
print("reinstalled", factory.read_label(), latest(), middle())
