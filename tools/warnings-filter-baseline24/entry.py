import sys
import warnings
import re
import issuer_a
import IssuerUpper

class ChildWarning(UserWarning):
    pass

def show(label, records):
    print(label, len(records))
    for item in records:
        print(str(item.message), item.category.__name__, item.lineno)

before = None
called = []
def replacement(pattern, flags=0):
    called.append(pattern)
    return before(pattern, flags)

mode = sys.argv[1]
if mode == 'old-default':
    with warnings.catch_warnings(record=True) as seen:
        issuer_a.issue('same')
        issuer_a.issue('same')
        issuer_a.second('same')
        IssuerUpper.issue('same')
        show('default', seen)
        with warnings.catch_warnings(record=True) as inner:
            warnings.simplefilter('ignore')
            issuer_a.issue('ignored')
            show('inner', inner)
        issuer_a.issue('same')
        show('restored', seen)
elif mode == 'old-order':
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter('always')
        warnings.simplefilter('ignore', append=True)
        issuer_a.issue('first')
        warnings.simplefilter('ignore')
        issuer_a.issue('hidden')
        warnings.simplefilter('always', append=True)
        issuer_a.issue('still hidden')
        warnings.simplefilter('always')
        issuer_a.issue('last', ChildWarning)
        show('ordered', seen)
elif mode == 'old-registry':
    for action in ('default', 'module', 'once'):
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter(action)
            issuer_a.issue('same')
            issuer_a.issue('same')
            issuer_a.second('same')
            IssuerUpper.issue('same')
            show(action, seen)
            warnings.simplefilter(action)
            issuer_a.issue('same')
            show('mutated', seen)
elif mode == 'old-re':
    pattern = re.compile('drop[0-9]+', re.I)
    print(bool(pattern.match('DROP12 then')), bool(pattern.match('prefix DROP12')), pattern.flags)
    re.purge()
    second = re.compile('drop[0-9]+', re.I)
    print(pattern is second, second.flags, bool(second.match('DROP12 then')))
elif mode == 'patterns':
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter('always')
        warnings.filterwarnings('ignore', message='drop[0-9]+', category=UserWarning, module='issuer')
        issuer_a.issue('DROP12 suffix')
        issuer_a.issue('prefix DROP12')
        issuer_a.issue('DROPalphabet')
        IssuerUpper.issue('DROP12 suffix')
        issuer_a.issue('DROP42 subclass', ChildWarning)
        issuer_a.issue('DROP42 other', DeprecationWarning)
        show('prefix/case/category', seen)
elif mode == 'module-case':
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter('always')
        warnings.filterwarnings('ignore', module='Issuer')
        IssuerUpper.issue('hide')
        issuer_a.issue('keep')
        warnings.filterwarnings('ignore', module='issuer_a$')
        issuer_a.issue('hide exact')
        IssuerUpper.issue('hide upper')
        show('module-only/case', seen)
elif mode == 'line':
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter('always')
        warnings.filterwarnings('ignore', message='x', lineno=3)
        issuer_a.issue('x first')
        issuer_a.second('x second')
        issuer_a.issue('y first', ChildWarning)
        warnings.filterwarnings('ignore', category=ChildWarning)
        issuer_a.second('child hidden', ChildWarning)
        issuer_a.second('user stays', UserWarning)
        show('line/category', seen)
elif mode == 'order':
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter('always')
        warnings.filterwarnings('always', 'x')
        warnings.filterwarnings('ignore', 'x', append=True)
        issuer_a.issue('x first')
        warnings.filterwarnings('ignore', 'x')
        issuer_a.issue('x hidden')
        warnings.filterwarnings('always', 'x', append=True)
        issuer_a.issue('x still-hidden')
        warnings.filterwarnings('always', 'x')
        issuer_a.issue('x last')
        show('append/prepend', seen)
elif mode == 'purge':
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter('always')
        warnings.filterwarnings('default', 'x')
        issuer_a.issue('x repeat')
        issuer_a.issue('x repeat')
        prior = re.compile('x', re.I)
        re.purge()
        fresh = re.compile('x', re.I)
        print('purged', prior is fresh, prior.flags == fresh.flags)
        warnings.filterwarnings('default', 'x', append=True)
        issuer_a.issue('x repeat')
        issuer_a.issue('x repeat')
        with warnings.catch_warnings(record=True) as inner:
            warnings.filterwarnings('ignore', 'x')
            issuer_a.issue('x suppressed')
            show('nested', inner)
        issuer_a.issue('x repeat')
        show('registry after duplicate/restoration', seen)
elif mode == 'invalid':
    fn = warnings.filterwarnings
    for args in (('invalid',), ('ignore', 42), ('ignore', '', 42), ('ignore', '', int), ('ignore', '', Warning, 42), ('ignore', '', Warning, '', -1), ('ignore', '', Warning, '', 2.5)):
        try:
            fn(*args)
        except Exception as error:
            print(type(error).__name__, str(error))
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter('always')
        for message_pattern, module_pattern in (('[', ''), ('x', '[')):
            try:
                fn('ignore', message_pattern, Warning, module_pattern)
            except Exception as error:
                print(type(error).__name__)
        issuer_a.issue('x still visible')
        show('no partial rule', seen)
elif mode == 'message-object':
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter('always')
        warnings.filterwarnings('ignore', 'x')
        try:
            issuer_a.issue(17, DeprecationWarning)
        except Exception as error:
            print(type(error).__name__)
        issuer_a.issue(UserWarning('X suppressed'), DeprecationWarning)
        issuer_a.issue(UserWarning('visible'), DeprecationWarning)
        show('actual text', seen)
elif mode == 'rebound':
    before = re.compile
    called = []
    re.compile = replacement
    try:
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter('always')
            warnings.filterwarnings('ignore', 'X')
            issuer_a.issue('x hidden')
            print('actual callback', called, len(seen))
    finally:
        re.compile = before
elif mode == 'empty-rebound':
    before = re.compile
    called = []
    re.compile = replacement
    try:
        with warnings.catch_warnings(record=True) as seen:
            warnings.filterwarnings('ignore')
            issuer_a.issue('suppressed')
            print('empty patterns', called, len(seen))
    finally:
        re.compile = before
elif mode == 'rebound-flag':
    before = re.I
    re.I = 0
    try:
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter('always')
            warnings.filterwarnings('ignore', module='issuer')
            issuer_a.issue('hidden module only')
            warnings.filterwarnings('ignore', message='X')
            IssuerUpper.issue('x lower visible')
            IssuerUpper.issue('X upper hidden')
            show('public flag', seen)
    finally:
        re.I = before
elif mode == 'public-filters':
    with warnings.catch_warnings():
        print(type(warnings.filters).__name__, len(warnings.filters[0]), warnings.filters[0][0])
        warnings.filterwarnings('ignore', 'x')
        print(type(warnings.filters[0][1]).__name__)
else:
    raise AssertionError(mode)
