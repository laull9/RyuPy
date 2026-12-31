def error(label, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except (TypeError, AttributeError) as exc:
        print(label, type(exc).__name__, str(exc))
    else:
        print(label, 'unexpected-success')

def exercise(label, method, source):
    one = method()
    two = method()
    print(label, 'cursor', type(one).__name__, one is two, iter(one) is one)
    print(label, 'first', next(one), next(two))
    source.append(30)
    print(label, 'live', next(one), next(one), next(two), next(two))
    print(label, 'terminal', next(one, 'done'))
    source.append(40)
    print(label, 'no-resurrection', next(one, 'done'), next(two), next(two, 'done'))

a = [10, 20]
print('availability', hasattr(a, '__getitem__'), hasattr(a, '__iter__'),
      hasattr(a, 'keys'), hasattr(a, '__madeup__'))
print('default', getattr(a, '__iter__', 'missing') == 'missing')
print('old-getitem', a.__getitem__(0), getattr(a, '__getitem__')(-1), list.__getitem__(a, 0))

root = list.__iter__
print('root-metadata', root.__name__, root.__qualname__, root.__objclass__ is list,
      root.__class__.__name__)
exercise('root', lambda: root(a), a)
b = [10, 20]
exercise('iter', lambda: iter(b), b)

c = [10, 20]
try:
    bound = c.__iter__
except AttributeError as exc:
    print('direct-missing', type(exc).__name__, str(exc))
else:
    print('bound-metadata', bound.__self__ is c, bound.__objclass__ is list,
          bound.__name__, bound.__qualname__, bound.__class__.__name__)
    direct = c.__iter__()
    print('direct', next(direct))
    other = getattr(c, '__iter__')
    print('getattr', other.__self__ is c, next(other()))
    exercise('saved', bound, c)
    error('bound-extra', bound, 1)
    error('bound-keyword', bound, unexpected=1)
error('root-no-self', root)
error('root-wrong', root, (1, 2))
error('root-extra', root, [1], 2)
error('root-keyword', root, [1], unexpected=1)

marker = []
items = [marker, '中', True]
cursor = list.__iter__(items)
print('identity', next(cursor) is marker, next(cursor), next(cursor))
numeric = [1, 2, 3]
bools = [True, False, True]
print('backing', list(list.__iter__(numeric)), list(list.__iter__(bools)))
shrink = [1, 2, 3]
cursor = list.__iter__(shrink)
print('shrink-first', next(cursor))
shrink.pop()
shrink.pop()
print('shrink-exhausted', next(cursor, 'done'))
shrink.append(7)
print('shrink-no-resurrection', next(cursor, 'done'))

t = (10, 20)
print('tuple-guard', hasattr(t, '__getitem__'), hasattr(t, '__iter__'),
      hasattr(tuple, '__getitem__'), hasattr(tuple, '__iter__'),
      t[0], list(iter(t)))
print('old-unrelated', hasattr(a, '__madeup__'), getattr(a, '__madeup__', 'fallback'))

class Own:
    def __iter__(self):
        return iter([99])

own = Own()
print('ordinary-user', hasattr(own, '__iter__'), next(own.__iter__()),
      hasattr(own, '__getitem__'))
