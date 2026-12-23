import journal
Old="old"
def peek():
    return Old
journal.callbacks.append(peek)
def fail(value):
    journal.events.append((peek(),value))
    if value==2:
        raise ValueError("stop")
    return value
class Old:
    items=(*tuple(fail(value) for value in (1,2,3)),9)
