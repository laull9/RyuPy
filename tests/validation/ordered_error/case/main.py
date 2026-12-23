import re
import sys
import alternate
import subject

print('owners', subject is sys.modules['subject'], alternate is sys.modules['alternate'],
      subject.re is re, re is sys.modules['re'])


def malformed():
    re.compile('[')


def native_failure():
    raise original


def switch_owner():
    subject.re = alternate
    raise original


def switch_attr():
    alternate.error = re.error
    raise original


def erase_name():
    del subject.re
    raise original


def erase_attr():
    del alternate.error
    raise original


def normal():
    pass


def run(label, action):
    try:
        result = subject.probe(action)
    except Exception as thrown:
        print(label, type(thrown).__name__, thrown.__context__ is original)
    else:
        print(label, result)


class error(Exception):
    pass


same_name = error
fake = alternate.error
alternate.error = TypeError
original = re.error('native')
run('regex', malformed)
run('native', native_failure)
run('after-switch', switch_owner)
run('after-attr', switch_attr)
alternate.error = same_name
run('unrelated', native_failure)
native = original
original = same_name('other')
run('actual', native_failure)
original = native
run('no-name', erase_name)
subject.re = alternate
run('no-field', erase_attr)
run('lazy', normal)
alternate.error = (TypeError, re.error)
run('value-tuple', native_failure)
alternate.error = (re.error, 2)
run('invalid-tuple', native_failure)

alternate.error = fake
run('fake-class', native_failure)
subject.re = re
run('restored', native_failure)
try:
    raise RuntimeError('later')
except RuntimeError as later:
    print('clean', later.__context__ is None)
try:
    re.error = ValueError
except NotImplementedError:
    print('native-write', 'refused')
else:
    print('native-write', re.error is ValueError)
