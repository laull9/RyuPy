from envelope import Envelope, events, deny
deny.append(1)
try:
    import records
except ValueError as e:
    print("first", str(e), events)
import records
x = records.Receipt(reference=7)
y = records.Receipt(reference=11)
print(x.reference, y.reference, repr(x), repr(y))
print(records.Receipt.__base__ is Envelope, type(x) is records.Receipt,
      isinstance(x, Envelope), isinstance(x, records.Receipt), type(x) is type(y))
print(events)
