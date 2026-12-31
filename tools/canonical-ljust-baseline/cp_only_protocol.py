# CP comparison only: no claim for new subclass or callback support in RyuPy.
events = []
class Text(str):
    def __str__(self):
        raise AssertionError('raw only')
    def __len__(self):
        raise AssertionError('raw only')
class Override(str):
    def ljust(self, *args):
        return 'override'
def site(text, width, fill):
    return text.ljust(width, fill)
class Index:
    def __index__(self):
        events.append('index')
        events.append(site('i', 3, '.'))
        return 5
class IntOnly:
    def __int__(self):
        events.append('int')
        return 5
class Bad:
    def __index__(self):
        events.append('bad')
        return '5'
class Throw:
    def __index__(self):
        events.append('throw')
        raise marker
marker = LookupError('original')
for width, fill in ((Index(), 'z'), (Index(), ''), (IntOnly(), 'x'), (Bad(), 'x'), (Throw(), 'x')):
    events.clear()
    try:
        r = site('abc', width, fill)
        print('cp-only-index', 'value', r, events)
    except Exception as error:
        print('cp-only-index', type(error).__name__, str(error), error is marker, events)
source = Text('abc')
for width, fill in ((2, Text('x')), (5, Text('x'))):
    for f in (source.ljust, lambda w, c: str.ljust(source, w, c)):
        r = f(width, fill)
        print('cp-only-text-subclass', width, type(r) is str, r is source, [ord(ch) for ch in r])
obj = Override('abc')
saved = obj.ljust
print('cp-only-override', obj.ljust(5), saved(5), str.ljust(obj, 5))
obj.ljust = lambda w: 'instance'
print('cp-only-shadow', obj.ljust(5), saved(5), str.ljust(obj, 5))
