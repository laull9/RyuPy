import re
import sys
import alternate
import subject


class Input:
    pass


def invoke(pattern, flags, ready):
    item = Input()
    item._re = ready
    item.pattern = pattern
    item.flags = flags
    return subject.probe(item)


print('owners', subject is sys.modules['subject'], alternate is sys.modules['alternate'],
      subject.re is re, re is sys.modules['re'])
print('compile', invoke('ab', 0, None).match('abc').group())
ready = re.compile('ab')
print('ready', invoke('[', 0, ready) is ready)
try:
    invoke('[', 0, None)
except ValueError as err:
    print('invalid', str(err), isinstance(err.__context__, re.error))
try:
    invoke(None, 0, None)
except TypeError as err:
    print('unrelated', err.__context__ is None)

alternate.compile = re.compile
alternate.error = TypeError
subject.re = alternate
try:
    invoke('[', 0, None)
except Exception as err:
    print('swapped', isinstance(err, re.error))
alternate.error = re.error
try:
    invoke('[', 0, None)
except ValueError as err:
    print('restored', isinstance(err.__context__, re.error))
