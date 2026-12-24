"""真实OS argv差分；不把参数写入Python夹具或环境变量，不使用shell字符串拼接。"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

CASES = {
    "none": [],
    "mixed": ["湘江😀", "", "a b", 'quote"inside', "C:\\test\\with space\\", "-x", "--",
              "--native", "--cpython-provider", "auto", "--include-module", "not_a_real_module",
              "--help", "--output-dir"],
    "exit": ["--exit", "37", "尾"],
    "empty": [""],
}
REJECT_TEXT = "run 应用参数必须为有效 Unicode"

def run(cmd, cwd, env=None, timeout=120):
    return subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)

def receipt(label, result):
    print("ACTUAL_ARGV", label, result.returncode, repr(result.stdout), repr(result.stderr), flush=True)
    return result.returncode, result.stdout, result.stderr

def invoke(label, command, cases, cwd, expected, env=None):
    for name, argv in cases.items():
        actual=receipt(label+"."+name,run([*command,*argv],cwd,env))
        assert actual == expected[name], (label,name,actual,expected[name])

def compare(cli, py39, py312, dotnet, reader, source, mode):
    root = pathlib.Path(tempfile.mkdtemp(prefix="ryupy-run-argv-"))
    src = root/"source";src.mkdir()
    entry=src/"entry.py";entry.write_bytes(source.read_bytes())
    print("SOURCE_SHA",hashlib.sha256(entry.read_bytes()).hexdigest(),flush=True)
    parent = root/"relocated";parent.mkdir()
    empty = parent/"empty";empty.mkdir()
    home=parent/"home";home.mkdir()
    tmp=parent/"tmp";tmp.mkdir()
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    if os.name!="nt":env["LC_ALL"]="en_US.UTF-8" if sys.platform=="darwin" else "C.UTF-8"
    expected={}
    for name, argv in CASES.items():
        for version, python in (("3.9.25", py39),("3.12.13",py312)):
            observed=receipt("cp"+version+"."+name,run([python,"-EBS","-X","utf8","entry.py",*argv],src,env))
            assert observed[0]==(37 if name=="exit" else 0) and not observed[2],(name,observed)
            if name not in expected:expected[name]=observed
            else:assert observed==expected[name],(name,observed,expected[name])
    # 原包装无参数仍可用；显式分隔符后的空列表不改变程序argv。
    for delim in ([],["--"]):
        actual=receipt("wrapper.zero"+repr(delim),run([cli,"--native","run","entry.py",*delim],src,env))
        assert actual==expected["none"],actual
    for name in ("mixed","exit","empty"):
        actual=receipt("wrapper."+name,run([cli,"--native","run","entry.py","--",*CASES[name]],src,env))
        if mode=="old":
            assert actual[0]!=expected[name][0] or actual[1:]!=expected[name][1:],actual
            assert not actual[1] and b"unexpected argument" in actual[2],actual
        else:assert actual==expected[name],actual

    # 无分隔符不吞未知app参数；build、编译flag和帮助仍保旧边界。
    for label, cmd in (
        ("bare-trailing",[cli,"--native","run","entry.py","ordinary"]),
        ("build-trailing",[cli,"--native","build","entry.py","--","ordinary"]),
    ):
        r=receipt(label,run(cmd,src,env));assert r[0]!=0 and not r[1] and b"unexpected argument" in r[2],r
    help_result=run([cli,"--native","run","--help"],src,env)
    assert help_result.returncode==0 and b"Usage" in help_result.stdout
    print("ACTUAL_RUN_HELP",repr(help_result.stdout),flush=True)
    if mode=="new":
        # 真实OS无效Unicode参数，不允许.NET替换后错误进入业务。
        if os.name=="nt":
            invalid=[cli,"--native","run","entry.py","--","\ud800"]
        else:
            invalid=[os.fsencode(cli),b"--native",b"run",b"entry.py",b"--",b"\xff"]
        try:
            observed=receipt("invalid-os-argument",run(invalid,src,env))
        except (UnicodeError,OSError) as err:
            # Windows父Python本身若无法创建该wide参数，则不伪造子进程证据。
            assert os.name=="nt",err
            print("WINDOWS_WIDE_INPUT_UNOBSERVED",repr(err),flush=True)
        else:
            assert observed[0]!=0 and not observed[1] and REJECT_TEXT.encode() in observed[2],observed

    jit=root/"jit"
    built=receipt("build-jit",run([cli,"--native","build","entry.py","-o",str(jit)],src,env,timeout=600))
    assert built[0]==0,built
    dlls=list(jit.rglob("entry.dll"));assert len(dlls)==1,dlls
    dll=dlls[0];print("JIT_DLL",hashlib.sha256(dll.read_bytes()).hexdigest(),flush=True)
    invoke("managed-jit",[dotnet,str(dll)],CASES,src,expected,env)

    prod=root/"prod"
    built=receipt("build-onefile",run([cli,"--native","build","entry.py","--onefile","-o",str(prod)],src,env,timeout=600))
    assert built[0]==0,built
    rsp=list((prod/"entry.build").rglob("*.ilc.rsp"));assert len(rsp)==1,rsp
    print("ACTUAL_ILC_RSP",hashlib.sha256(rsp[0].read_bytes()).hexdigest(),flush=True)
    dlls=[]
    for line in rsp[0].read_text(encoding="utf-8-sig").splitlines():
        candidate=line.strip().removeprefix("-r:").strip('"')
        if candidate.lower().endswith("entry.dll") and pathlib.Path(candidate).is_file():
            dlls.append(pathlib.Path(candidate))
    assert len(dlls)==1,dlls
    p=run([dotnet,reader,str(dlls[0])],src,env)
    assert p.returncode==0,p.stderr
    data=json.loads(p.stdout);calls=[i["Arg"] for m in data["Methods"] for i in m["IL"]
         if i["Op"] in ("call","callvirt") and isinstance(i["Arg"],str)]
    assert calls and not any("RyuPy.CPython" in call for call in calls),calls
    print("ACTUAL_ARGV_PE",len(calls),data["Sha256"],flush=True)
    folder=prod/"entry.onefile"
    name="entry.exe" if os.name=="nt" else "entry"
    assert [p.name for p in folder.iterdir()]==[name],list(folder.iterdir())
    app=parent/name;shutil.copy2(folder/name,app)
    print("MOVED_BINARY",sys.platform,hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
    shutil.rmtree(src);shutil.rmtree(jit);shutil.rmtree(prod)
    assert not any(p.suffix in (".py",".dll") for p in parent.rglob("*"))
    # Linux另做真实loader审计；Windows/macOS的argv语义与物理单文件证据独立，不冒称loader检查。
    moved_env={"PATH":"","HOME":str(home),"TMPDIR":str(tmp),"PYTHONHOME":"/absent","DOTNET_ROOT":"/absent"}
    if os.name=="nt":
        moved_env.update({k:os.environ[k] for k in ("SystemRoot","WINDIR","ComSpec") if k in os.environ})
        moved_env.update(TEMP=str(tmp),TMP=str(tmp),USERPROFILE=str(home))
    else:moved_env["LC_ALL"]="en_US.UTF-8" if sys.platform=="darwin" else "C.UTF-8"
    invoke("moved-onefile",[str(app)],CASES,empty,expected,moved_env)
    if sys.platform.startswith("linux"):
        loader_env=dict(moved_env,LD_DEBUG="libs",LD_DEBUG_OUTPUT=str(parent/"ld"))
        r=receipt("linux-loader",run([str(app),*CASES["mixed"]],empty,loader_env));assert r==expected["mixed"],r
        logs=list(parent.glob("ld.*"));assert len(logs)>=2 and all(p.stat().st_size for p in logs),logs
        loaded=b"".join(p.read_bytes() for p in logs).lower()
        assert not any(x in loaded for x in (b"libpython",b"ryupy.cpython",b"libcoreclr",b"libhostfxr"))
        print("ACTUAL_LINUX_LOADER_NO_PYTHON",len(logs),flush=True)
    print("ACTUAL_ARGV_DIFFERENTIAL_COMPLETE",mode,sys.platform,flush=True)

if __name__=="__main__":
    compare(sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5],pathlib.Path(sys.argv[6]),sys.argv[7])
