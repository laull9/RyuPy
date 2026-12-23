import envelope
import alternate
saved = envelope.Envelope
try:
    import twist
except NotImplementedError as e:
    print(str(e), envelope.events, alternate.observed)
envelope.Envelope = saved
import records
print(records.Receipt.__base__ is saved)
