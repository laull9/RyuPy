import ledger

tb = 'module'
te = 'module alias'


def process(mode, problem, mapping):
    try:
        raise problem
    except TypeError as te:
        ledger.add(mode)
        if mode != 'empty':
            tb = te.__traceback__
            if tb is None or tb is not te.__traceback__ or te is not problem:
                raise RuntimeError('missing traceback')
        del tb
        if mode == 'repeat':
            del tb
        if mode == 'read':
            return tb
        if mode == 'mapping':
            return mapping['missing']
        if mode == 'again':
            raise
        if mode == 'bind':
            tb = mapping['value']
            return tb
    return te


def loop(problem):
    tb = 41
    for i in (0, 1):
        try:
            raise problem
        except TypeError as te:
            if i == 0:
                del tb
                continue
            return tb


ledger.add('begin')
if len(ledger.events) == 1:
    process('mapping', ledger.initial, {})
ledger.add('ready')
