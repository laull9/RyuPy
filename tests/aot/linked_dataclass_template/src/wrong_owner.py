import envelope
import alternate
original = envelope.Envelope
envelope.Envelope = alternate.Envelope
try:
    import records
except NotImplementedError as e:
    print(str(e), envelope.events, alternate.observed)
envelope.Envelope = original
import records
print(records.Receipt.__base__ is original, envelope.events)
