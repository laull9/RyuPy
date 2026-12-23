"""原版 CPython 逐 opcode 真值与独立原生合同各自取证；后者不是完整 pyparsing。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2]
COMMON = runpy.run_path(str(HERE.parent / 'local_name_annotations/check.py'))
run_case = COMMON['run_case']
check = COMMON['check']
DIGEST = 'a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad'
EXPECTED = b"""first missing True
cached True ['begin', 'mapping', 'begin', 'ready']
rebound True
empty UnboundLocalError False True
read UnboundLocalError False True
repeat UnboundLocalError False True
alias UnboundLocalError False False
mapping KeyError False True
again TypeError True False
wrong ValueError True False
loop UnboundLocalError False True
module module alias
['begin', 'mapping', 'begin', 'ready', 'bind', 'empty', 'read', 'repeat', 'alias', 'mapping', 'again']
"""
REJECTED = {
    'alias': "def f():\n    try: pass\n    except TypeError as te: del te\n",
    'cell': "def f(tb):\n    held = lambda: tb\n    try: pass\n    except TypeError as te: del tb\n",
    'multi': "def f(tb, y):\n    try: pass\n    except TypeError as te: del tb, y\n",
    'free': "def g(tb):\n    def f():\n        nonlocal tb\n        try: pass\n        except TypeError as te: del tb\n",
    'suspended': "def f(tb):\n    yield 1\n    try: pass\n    except TypeError as te: del tb\n",
    'outside': "def f(tb):\n    try: pass\n    except TypeError as te: pass\n    del tb\n",
}


def original(options, temp):
    dist = options.archive
    if not dist:
        # 沿仓库锁和归档提取器，仅获取未修改的 3.1.2，不装包。
        sys.path.insert(0, str(BASE / 'tests'))
        import fetch_projects
        dist = temp / '_dist/pyparsing-3.1.2.tar.gz'
        row, = [s.split('\t') for s in (BASE / 'tests/projects/lock.tsv').read_text().splitlines()
                if s.startswith('pyparsing\t')]
        check(row[:4] == ['pyparsing', '3.1.2', dist.name, DIGEST] and
              row[4].startswith('https://files.pythonhosted.org/packages/'), row)
        dist.parent.mkdir()
        check(fetch_projects.download(row[4], dist) == DIGEST and
              sha256(dist.read_bytes()).hexdigest() == DIGEST, '归档')
        fetch_projects.extract(dist, temp / 'pyparsing-3.1.2')
    results = []
    for cp, version in [(options.python, '3.12.13'), (options.older, '3.9.25')]:
        check(subprocess.check_output([cp, '-IBS', '-c', 'import sys;print(sys.version.split()[0])']).strip()
              == version.encode(), version)
        p = subprocess.run([cp, '-IBS', HERE / 'original.py', dist], capture_output=True, timeout=90)
        check(p.returncode == 0 and not p.stderr, p.stderr)
        results.append(json.loads(p.stdout))
        (options.evidence / ('original-' + version + '.json')).write_bytes(p.stdout)
    check(results[0] == results[1], results)
    print('原版处理器 CPython', results[0])


def main():
    parser = argparse.ArgumentParser()
    for arg in ('python', 'older', 'ryupy', 'archive', 'evidence'):
        parser.add_argument('--' + arg, required=arg not in ('ryupy', 'archive'), type=Path)
    opts = parser.parse_args()
    check(__debug__ and all(p is None or p.is_absolute() for p in vars(opts).values()), '绝对路径，禁 -O')
    opts.evidence.mkdir()
    with tempfile.TemporaryDirectory(prefix='handler-source-') as folder:
        original(opts, Path(folder).resolve())
    with tempfile.TemporaryDirectory(prefix='handler-contract-') as folder:
        root = Path(folder).resolve()
        for tag, code in REJECTED.items():
            reason = '暂不支持该 del 目标' if tag == 'cell' else '非模块/global裸名del目标'
            run_case(root, opts, tag, {'entry.py': 'import subject\n', 'subject.py': code}, b'', rejected=reason)
        # 原式嵌套函数仅做独立 JIT 语义控制；AOT 仍拒绝嵌套 def。
        captures = {'subject.py': (HERE / 'case/capture.py').read_text(),
                    'entry.py': (HERE / 'case/capture_entry.py').read_text()}
        run_case(root, opts, 'capture', captures, b'called 3\n3\ncalled 6\n6\n')
        sources = {k: (HERE / 'case' / k).read_text() for k in ('ledger.py', 'entry.py', 'subject.py')}
        run_case(root, opts, 'handler', sources, EXPECTED, build=True)


if __name__ == '__main__':
    main()
