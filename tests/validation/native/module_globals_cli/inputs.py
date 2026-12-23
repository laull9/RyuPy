"""原版 six 七行元数据输入和独立对照。应用不安装钩子、不替换内建。"""
from hashlib import sha256
import tarfile

# 不把片段放到 __main__。原始字节经普通 import 执行，使用真实非空 spec。
SLICE = b'''import sys, subject
s = subject.__spec__
print(sys.modules['subject'] is subject, s is subject.__dict__['__spec__'])
print(subject.__package__, s.name, s.loader is not None, s.loader is subject.__loader__, s.origin == subject.__file__)
print(subject.__path__, s.submodule_search_locations, subject.__path__ is s.submodule_search_locations)
'''
OWNER = b'''original = globals()
def read():
    return globals()
def passed(globals):
    return globals()
'''
ALIASES = b'''import subject
d = subject.__dict__
print(subject.original is d, subject.read() is d)
def old():
    return d
def other():
    return fake
fake = {"token": 9}
d["globals"] = other
print(subject.read() is fake, subject.passed(old) is d)
del d["globals"]
print(subject.read() is d, subject.passed(other) is fake)
d["token"] = 8
print(subject.token, fake["token"])
d["__dict__"] = fake
print(subject.__dict__ is d, subject.read() is d)
try:
    subject.__dict__ = fake
except AttributeError:
    print("readonly", subject.read() is d)
'''
FALLBACK = b'''d = globals()
initial = d.pop("__spec__")
print(d.get("__spec__") is None, __spec__.name, initial is __spec__)
'''
SHADOW = b'''d = globals()
d["__spec__"] = None
print("__spec__" in d, __spec__ is None)
d["fresh_token"] = 2
d.pop("fresh_token")
try:
    print(fresh_token)
except NameError:
    print("missing")
'''
INDIRECT = b'''alias = globals
box = alias()
'''
CALLS = b'''import subject
d = subject.__dict__
events = []
error = ValueError("sentinel")
def number():
    events.append(1)
    return 17
def original():
    events.append(2)
    return d
def fail():
    events.append(3)
    raise error
d["globals"] = number
print(subject.read(), subject.passed(number))
d["globals"] = original
print(subject.read() is d, subject.passed(original) is d)
d["globals"] = fail
try:
    subject.read()
except ValueError as e:
    print(e is error)
try:
    subject.passed(fail)
except ValueError as e:
    print(e is error)
del d["globals"]
print(subject.read() is d, events)
'''

def cases(root, archive):
    lock = (root / "tests/projects/lock.tsv").read_bytes()
    app = (root / "tests/projects/entries/six_sample.py").read_bytes()
    assert sha256(lock).hexdigest() == "108a09f5f7d506e2dc4cb5157dc51b0c3e1891334ebfaa20ae0ad9800fe34f78"
    assert sha256(app).hexdigest() == "dd4a8d034ad6d74d78e1bf3f96a57f8d30ccced78c6b7ff2b33ac91d09968b4a"
    assert sha256(archive.read_bytes()).hexdigest() == "1e61c37477a1626458e36f7b1d82aa5c9b094fa4802892072e49de9c60c4c926"
    with tarfile.open(archive) as tar:
        src = tar.extractfile("six-1.16.0/six.py").read()
    assert sha256(src).hexdigest() == "4ce39f422ee71467ccac8bed76beb05f8c321c7f0ceda9279ae2dfa3670106b3"
    body = b"".join(src.splitlines(keepends=True)[975:982])
    assert sha256(body).hexdigest() == "9a3823253ab3c6551c36fd21e176290705e4ad76bcb76a403fb131ab0e24fd4d"
    # 未授权直接调用、裸别名、完整六均应明确拒绝；fallback 是正项，不能按预期失败豁免。
    return dict(raw=(SLICE, body), independent=(ALIASES, OWNER), callable=(CALLS, OWNER),
                shadow=(b"import subject\n", SHADOW), fallback=(b"import subject\n", FALLBACK),
                disabled=(SLICE, body),
                bare=(b"import subject\nprint(subject.box is subject.__dict__)\n", INDIRECT),
                full=(app, src))
