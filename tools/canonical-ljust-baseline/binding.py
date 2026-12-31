# Error ordering and method identity for exact receiver/canonical root.
def invoke_direct(text, *args, **keywords):
    return text.ljust(*args, **keywords)

def invoke_saved(text, *args, **keywords):
    method = text.ljust
    return method(*args, **keywords)

def invoke_root(text, *args, **keywords):
    return str.ljust(text, *args, **keywords)

def run(label, call, *args, **kwargs):
    try:
        result = call(*args, **kwargs)
    except (AttributeError, TypeError, OverflowError, ValueError) as error:
        print('binding', label, type(error).__name__, str(error))
    else:
        print('binding', label, 'value', result)

for call in (invoke_direct, invoke_saved, invoke_root):
    name = call.__name__
    run(name + ':missing-width', call, 'abc')
    run(name + ':extra', call, 'abc', 5, 'x', 'y')
    run(name + ':keyword-width', call, 'abc', width=5)
    run(name + ':keyword-fill', call, 'abc', 5, fillchar='x')
    run(name + ':bad-keyword-first', call, 'abc', 5, 'x', 'y', nope=1)
    run(name + ':float', call, 'abc', 2.0, 'x')
    run(name + ':none', call, 'abc', None, 'x')
    run(name + ':str-width', call, 'abc', '2', 'x')
    run(name + ':positive-ssize-overflow', call, 'abc', 1 << 63, 'x')
    run(name + ':negative-ssize-overflow', call, 'abc', -(1 << 63)-1, 'x')
    run(name + ':wide-before-fill', call, 'abc', 1 << 100, '')
    run(name + ':empty-fill-no-pad', call, 'abc', 0, '')
    run(name + ':multi-fill-no-pad', call, 'abc', -1, 'xy')
    run(name + ':split-surrogate-fill', call, 'abc', 0, chr(0xd83d)+chr(0xde00))
    run(name + ':numeric-fill', call, 'abc', 0, 1)
    run(name + ':bytes-fill', call, 'abc', 0, b'x')
    run(name + ':none-fill', call, 'abc', 0, None)
run('bad-receiver', invoke_root, 1, 4)
try:
    str.ljust()
except (AttributeError, TypeError) as error:
    print('binding', 'missing-root-self', type(error).__name__, str(error))
try:
    text = 'abc' + str(123)
    descriptor = str.ljust
    method = text.ljust
    print('metadata', descriptor is str.ljust, descriptor.__objclass__ is str, descriptor.__name__,
          method.__self__ is text, method.__name__, method(2) is text)
except AttributeError as error:
    print('metadata', 'missing', type(error).__name__, str(error))
