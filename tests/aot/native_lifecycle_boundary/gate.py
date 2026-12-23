"""生命周期验收：严格分开当前边界、CP 收集控制和显式调用。成功不是析构协议已实现。"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"utf8_buffer"))
import gate as previous
native=previous.gate


def main():
    p=argparse.ArgumentParser()
    for name in ("cli","cp39","evidence"):
        p.add_argument("--"+name, type=lambda s: Path(s).resolve(), required=True)
    o=p.parse_args()
    assert sys.version_info[:3] == (3,12,13)
    assert subprocess.check_output([o.cp39,"-V"]).strip() == b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    for case in ("explicit","owner","stream_guard","unraisable","cycle_oracle"):
        evidence=o.evidence/case/"evidence"; evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/"main.py"; shutil.copyfile(HERE/(case+".py"),source)
            a,b=[subprocess.run([exe,"-IBS",source],cwd=root,env=env,capture_output=True,timeout=30) for exe in (sys.executable,o.cp39)]
            assert a.returncode == b.returncode == 0 and a.stdout == b.stdout and a.stdout and not (a.stderr or b.stderr)
            (evidence/"cp39.stdout").write_bytes(b.stdout); (evidence/"cp312.stdout").write_bytes(a.stdout)
            if case == "cycle_oracle":
                assert a.stdout == b"before 0 True\nafter [('weak', True), ('finalize', 'a', True)] 1 True\nrevived True True\nagain [('weak', True), ('finalize', 'a', True)] 0\n"
                print(case,"仅双版本 CP 收集对照，不计作 RyuPy 通过",flush=True)
                continue
            if case == "explicit":
                prefix=b"identity method True True\nlive ['meter', 'meter']\n"
                assert a.stdout == prefix+b"released ['meter', 'meter', 'meter']\n"
                expected=prefix+b"released ['meter', 'meter']\n"
            elif case == "owner":
                assert a.stdout == b"manual None None True\nowned True False\nafter return True\nin handler False\nafter handler True\n"
                expected=a.stdout.replace(b"after return True",b"after return False").replace(b"after handler True",b"after handler False")
            elif case == "stream_guard":
                assert a.stdout == b"published False\nevents []\n"
                expected=b"refused True unsupported native UTF-8 subclass member: __del__\nevents []\n"
            else:
                assert a.stdout == b"explicit intentional 0\nouter True\ncallbacks [(True, 'intentional', True, True, True)]\n"
                expected=b"hook refused replacement of sys.unraisablehook is not supported\n"
            for pic in ("0","1"):
                arm="jit"+pic
                row=native.run_process([o.cli,"--native","run",source],root,dict(env,RYUPY_PIC=pic),evidence/arm,120,evidence,check=False)
                output=native.streams(evidence,arm)
                assert not row["failure"] and row["exit"] == 0 and output == (expected,b""),(case,row,output)
            row,binary=native.build(o.cli,source,[],root/"build",evidence,env)
            assert binary is not None, (case,row)
            row,output=native.relocate(binary,root,evidence)
            assert not row["failure"] and row["exit"] == 0 and output == (expected,b""),(case,row,output)
            print(case,"纯原生双 PIC 与搬迁 OneFile 已复现明确差异/拒绝",flush=True)


if __name__ == "__main__":
    main()
