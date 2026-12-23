from ledger import events
events.append('q')
def live():
    return globals()
def __getattr__(name):
    events.append('get:' + name)
    raise AttributeError(name)
