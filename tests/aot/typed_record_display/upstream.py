"""只提取已锁版本的原类声明；该独立反例不是项目入口，更不应算作整包成功。"""
import ast
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

def main():
    cli, cp39, tar = map(lambda s: Path(s).resolve(), sys.argv[1:])
    assert sha256(tar.read_bytes()).hexdigest() == "a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad"
    with tarfile.open(tar) as fp:
        raw = fp.extractfile("pyparsing-3.1.2/pyparsing/__init__.py").read()
    assert sha256(raw).hexdigest() == "946049f0c323d415bf58dbec3b41f308dfaf2fcad4cff1e1db06a77098182877"
    node, = [n for n in ast.parse(raw).body if isinstance(n,ast.ClassDef) and n.name=="version_info"]
    # 仅宿主和实例化是自建的；整个类（含三个成员）逐字保留。
    definition = b"".join(raw.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
    assert node.lineno == 99
    source = b'from typing import NamedTuple\n__version_time__="test"\n' + definition + b'\nx=version_info(1,2,3,"final",4)\nprint(x.__version__,str(x),repr(x))\n'
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"main.py";path.write_bytes(source)
        def run(*argv): return subprocess.run([*argv,path],cwd=tmp,capture_output=True)
        left,right=run(sys.executable,"-IBS"),run(cp39,"-IBS")
        assert (left.returncode,right.returncode,left.stderr,right.stderr)==(0,0,b"",b"")
        assert left.stdout==right.stdout and b"__main__.version_info(major=1," in left.stdout
        native=run(cli,"--native","run")
        assert native.returncode==1 and not native.stdout and native.stderr.splitlines()[-1]==b"NotImplementedError: NamedTuple class slot __version__ is not supported"
        print("未改上游类负控：双 CP 一致，原生在 __version__ 定义期继续拒绝；未测试整包。")

if __name__=="__main__": main()
