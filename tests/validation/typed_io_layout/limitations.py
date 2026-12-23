"""精确布局和标准流的反例。已知不相等不是兼容通过，更不能据此切换默认。"""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
from gate import check
from product import command, OPTION

INPUT = '''import io
import sys
import codecs

class Inspector(io.TextIOWrapper):
    def marker(self):
        return "reader"
print(Inspector.__bases__[0] is io.TextIOWrapper)
print(type(sys.stdout) is io.TextIOWrapper, sys.stdout.__class__ is io.TextIOWrapper)
codec = codecs.lookup("utf-8")
print(codec.name, codec is codecs.lookup("utf-8"))
try:
    print(codecs.lookup("cp1252").name)
except NotImplementedError as error:
    print("rejected:", str(error))
print(codecs.lookup("utf-8") is codec)
'''


def verify(proof):
    oracle = (proof / 'oracle.out').read_bytes().splitlines()
    observed = (proof / 'observed.out').read_bytes().splitlines()
    check(not (proof / 'observed.err').read_bytes(), "unexpected stderr")
    check(oracle == [b'True', b'True True', b'utf-8 True', b'cp1252', b'True'], oracle)
    check(len(observed) == len(oracle), observed)
    for index in (0, 2, 4):
        check(observed[index] == oracle[index], "native class base or UTF-8 identity")
    check(observed[3] == b'rejected: codec outside frozen utf-8 interface', "cold codec admission")
    check(observed[1] == b'False False', "re-review standard stream type and resource ownership")
    info = json.loads((proof / 'report.json').read_bytes())
    check(info['state'] == 'closed' and not info['synchronization_failure'] and not any(info[key] for key in
          ('pending_releases', 'late_releases', 'active_leases', 'handles', 'managed_roots')), "shutdown")
    check(info['native_interface_policy'] == dict(schema=1, module_provider=False, published=True,
          utf8_acquisitions=3, cold_rejections=1, runtime_complete=False), "interface usage")
    check(info['execution_audit']['runtime_frames'] == 0, "unexpected CP dispatch")
    print("KNOWN_MISMATCH: type(sys.stdout) 和 sys.stdout.__class__ 不是实际 C 层 TextIOWrapper。")
    print("UNSUPPORTED: cp1252 为未授权的冷查找。两项均不计兼容通过。")


def run(cli, work):
    work.mkdir()
    src = work / 'input'
    src.mkdir()
    (src / 'consumer.py').write_text(INPUT)
    p = subprocess.run([sys.executable, '-EBS', 'consumer.py'], cwd=src, capture_output=True, check=True)
    check(not p.stderr, "oracle")
    (work / 'oracle.out').write_bytes(p.stdout)
    target = work / 'candidate'
    p = command(cli, src, 'consumer', target, [OPTION])
    check(p.returncode == 0, p.stderr[:400])
    shutil.rmtree(src)
    env = dict(PATH='/absent', PYTHONHOME='/missing', PYTHONPATH='/missing', LC_ALL='C.UTF-8',
               DOTNET_ROOT=os.environ['DOTNET_ROOT'], RYUPY_CPYTHON_REPORT=str(work / 'report.json'),
               RYUPY_CPYTHON_EXECUTION_AUDIT='1')
    p = subprocess.run([target / 'consumer'], env=env, cwd=work, capture_output=True)
    (work / 'observed.out').write_bytes(p.stdout)
    (work / 'observed.err').write_bytes(p.stderr)
    check(p.returncode == 0, p.stderr[:400])
    verify(work)


if __name__ == "__main__":
    run(*(Path(x).resolve() for x in sys.argv[1:]))
