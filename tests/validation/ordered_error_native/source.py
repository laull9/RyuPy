"""原包描述符走真实 CPython；自由函数仅保留原方法体字节，不覆盖类或缓存协议。"""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tarfile

DIST = 'a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad'
HERE = Path(__file__).resolve().parent


def need(ok, message):
    if not ok:
        raise ValueError(message)


def check(dist):
    need(sha256(dist.read_bytes()).hexdigest() == DIST and 'pyparsing' not in sys.modules, '未锁定归档')
    pkg = dist.parent.parent / 'pyparsing-3.1.2/pyparsing-3.1.2/pyparsing'
    files = {}
    with tarfile.open(dist, 'r:gz') as src:
        for x in src.getmembers():
            if x.isfile() and x.name.startswith('pyparsing-3.1.2/pyparsing/') and x.name.endswith('.py'):
                path = pkg / x.name.split('/', 2)[2]
                need(path not in files and path.resolve(strict=True) == path, path)
                files[path] = src.extractfile(x).read()
    def verify():
        need(set(pkg.rglob('*.py')) == set(files) and all(p.read_bytes() == v for p, v in files.items()),
             '源码变化')
    verify()
    core = pkg / 'core.py'
    body = b''.join(files[core].splitlines(True)[3046:3053])
    excerpt = (HERE / 'case/subject.py').read_bytes()
    need(excerpt == b'import re\n\n\ndef probe(self):\n' + body, '自由函数改动原方法体')
    sys.path.insert(0, str(pkg.parent))
    import pyparsing
    cls = pyparsing.Regex
    descriptor = vars(cls)['re']
    func = descriptor.func
    need(type(descriptor).__name__ == 'cached_property' and Path(func.__code__.co_filename) == core
         and func.__code__.co_firstlineno == 3045 and func.__globals__['re'] is re, '不是原描述符')
    events = []

    def observe(frame, event, arg):
        if frame.f_code is not func.__code__:
            return None
        if event == 'line' and 3047 <= frame.f_lineno <= 3053:
            events.append(frame.f_lineno)
        return observe

    good = cls('ab')
    bad = cls('[')
    ready = re.compile('ac')
    cached = cls(ready)
    need(all('re' not in vars(x) for x in (good, bad, cached)), '非冷态')
    sys.settrace(observe)
    try:
        compiled = good.re
        need(compiled.match('abc').group() == 'ab' and good.re is compiled and
             vars(good)['re'] is compiled, '正则缓存')
        need(cached.re is ready, '既有对象')
        failures = []
        for _ in range(2):
            try:
                bad.re
            except ValueError as exc:
                need(str(exc) == "invalid pattern ('[') passed to Regex" and type(exc.__context__) is re.error,
                     '错误链')
                failures.append(exc)
            else:
                raise AssertionError('坏模式未拒绝')
            need('re' not in vars(bad), '失败污染描述符缓存')
        need(failures[0] is not failures[1], '错误对象被缓存')
    finally:
        sys.settrace(None)
    verify()
    need(events.count(3051) == 3 and events.count(3052) == events.count(3053) == 2 and
         events.count(3048) == 1, events)
    return {'core_sha256': sha256(files[core]).hexdigest(), 'descriptor_lines': events,
            'body_sha256': sha256(body).hexdigest(), 'body_lines': [3047, 3053],
            'free_function_body_lines': [5, 11], 'free_function_is_descriptor': False}


if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1]))))
