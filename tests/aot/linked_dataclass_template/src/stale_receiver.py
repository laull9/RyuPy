from envelope import deny, escaped, events
deny.append(1)
try:
    import records
except ValueError:
    print("failed", len(escaped))
stale = escaped[0]
try:
    stale(reference=15)
except NotImplementedError as e:
    print(str(e), events)
import records
print(stale is records.Receipt, records.Receipt(reference=8).reference)
