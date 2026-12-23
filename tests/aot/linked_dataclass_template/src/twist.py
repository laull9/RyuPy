import envelope
import alternate
from envelope import Envelope as Root


def change():
    envelope.events.append("changed")
    envelope.Envelope = alternate.Envelope
    return "body-value"


class Turn(Root):
    kind = change()
    label: str
