"""Unscored joint feasibility, never a rate. N=192 fixed before R measurements.
Labels C/c=independent launches of same CPython3.12.13, R/r=same moved NativeAOT.
These duplicate launches are NOT independent A/A builds. Three counterbalanced
blocks; original process separately from repeated-work driver doses 1N/2N/3N.
First refusal (host/bytes immediately, >15s per child, <20ms or adjacent <500ms per block)
terminates; no alternative dose, rescoring or defaults. CPython3.9.25 oracle only.
"""
import shutil, time, xml.etree.ElementTree as ET
import hashlib, json, os
from pathlib import Path
import subprocess, sys, tarfile, tempfile
from urllib.request import urlopen
sys.path.insert(0,str(Path(__file__).resolve().parent))
from screen import snapshot, check, pilot

import tomllib, time
LOCK = "tomli\t2.0.1\ttomli-2.0.1.tar.gz\tde526c12914f0c550d15924c62d72abc48d6fe7364aa87328337a31007fe8a4f\thttps://files.pythonhosted.org/packages/c0/3f/d7af728f075fb08564c5949a9c95e44352e23dee646869fa104a3b2060a3/tomli-2.0.1.tar.gz"
INPUT = "a2986a20c470f67170296e72c3fc4a4c0eec02d22ddb4947ae4fedccb3ad63db"
OUTPUT = "91efa83416636846d201e17b4e41e1dc512e88ebfa18792f631a06cd5550a408"
N = 192
CLEAN = dict(PATH="", LC_ALL="C.UTF-8", COLUMNS="80", NO_COLOR="1", PYTHONHASHSEED="0")
LABELS = "CRcr"
ORDER = ((0,1,3,2),(1,2,0,3),(2,3,1,0))
H = lambda b: hashlib.sha256(b).hexdigest()

def label_order(k,d):
    return ''.join(LABELS[(i+k+d)%4] for i in ORDER[0])

def fetch(root, name):
    assert LOCK in Path("tests/projects/lock.tsv").read_text().splitlines()
    mod,version,file,sha,url=LOCK.split("\t")
    assert (mod,version)==(name,"2.0.1")
    src=root/file
    for i in range(3):
        try:
            with urlopen(url,timeout=30) as r: raw=r.read(4_000_001)
            break
        except OSError:
            if i==2: raise
            time.sleep(2)
    assert len(raw)<=4_000_000 and H(raw)==sha
    src.write_bytes(raw)
    pkg=root/"tomli"
    pkg.mkdir()
    files={}
    with tarfile.open(src) as tf:
        for m in tf:
            f=Path(m.name)
            if str(f.parent)!="tomli-2.0.1/src/tomli" or f.suffix!=".py": continue
            assert m.isfile() and f.name not in files and 0<m.size<1000000
            body=tf.extractfile(m).read()
            (pkg/f.name).write_bytes(body)
            files[f.name]=H(body)
    assert set(files)=={"__init__.py","_parser.py","_types.py","_re.py"}
    print("locked archive and package",sha,files,flush=True)

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def provenance(dest, binary, runtime_sha):
    build = (dest / "entry.build").resolve(strict=True)
    attempt, = build.glob("attempt-*")
    attempt = attempt.resolve(strict=True)
    if attempt.parent != build:
        raise AssertionError("attempt escaped build root")
    project, = attempt.rglob("Host.csproj")
    host = project.parent
    xml = ET.parse(project)
    name = xml.findtext("./PropertyGroup/AssemblyName") or ""
    if not name.startswith("RyuPyAotHost_") or xml.findtext("./PropertyGroup/PublishAot") != "true":
        raise AssertionError("unexpected publish host")
    refs = xml.findall("./ItemGroup/Reference/HintPath")
    targets = {Path(n.text).name: Path(n.text).resolve(strict=True) for n in refs}
    if len(refs) != 2 or set(targets) != {"entry.dll", "RyuPy.Runtime.dll"}:
        raise AssertionError(("unexpected host references", targets))
    if any(not p.is_relative_to(attempt) for p in targets.values()):
        raise AssertionError("managed reference escaped build attempt")
    if digest(targets["RyuPy.Runtime.dll"]) != runtime_sha:
        raise AssertionError("staged runtime differs from the matching CLI build")
    rsp, = attempt.rglob("*.ilc.rsp")
    host_dll = name + ".dll"
    inputs = {}
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        arg = line.strip()
        ref = arg.startswith("-r:")
        candidate = Path(arg.removeprefix("-r:").strip('"'))
        key = candidate.name
        if key.lower() == "ryupy.cpython.dll" or "libpython" in key.lower():
            raise AssertionError("unexpected CPython input to ILC")
        if key not in targets and key != host_dll:
            continue
        if key in inputs or ref != (key in targets):
            raise AssertionError(("duplicate or misclassified ILC input", key))
        path = (host / candidate).resolve(strict=True)
        if not path.is_relative_to(attempt):
            raise AssertionError(("ILC input escaped build attempt", path))
        sha = digest(path)
        if key in targets and sha != digest(targets[key]):
            raise AssertionError(("ILC reference is not the staged input", key))
        inputs[key] = {"path": str(path.relative_to(attempt)), "sha256": sha}
    if inputs.keys() != {*targets, host_dll}:
        raise AssertionError(("incomplete actual ILC inputs", inputs))
    sdk = (host / "sdk.version").read_text(encoding="utf-8-sig").strip()
    if sdk != "10.0.403":
        raise AssertionError(("publish SDK changed", sdk))
    elf_sha = digest(binary)
    if digest(host.parent / "publish" / name) != elf_sha:
        raise AssertionError("published ELF differs from distribution")
    return {
        "attempt": attempt.name, "sdk": sdk, "project_sha256": digest(project),
        "response_sha256": digest(rsp), "embedded_runtime_sha256": runtime_sha,
        "elf_sha256": elf_sha, "inputs": inputs
    }



def build(root, label, oracle, raw, cli, runtime_sha, inp, baseline):
    src=root/("src-"+label)
    src.mkdir()
    entry=src/"entry.py"
    entry.write_bytes(raw)
    pkg=src/"tomli"
    shutil.copytree(oracle/"tomli",pkg)
    shutil.copyfile(oracle/"Cargo.lock",src/"Cargo.lock")
    assert digest(src/"Cargo.lock")==INPUT
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    jit=subprocess.run([cli,"--native","run",entry],cwd=src,env=env,input=inp,capture_output=True,timeout=180)
    print(label, "native JIT", jit.returncode, H(jit.stdout), jit.stderr[:600],flush=True)
    assert (jit.returncode,jit.stdout,jit.stderr)==(0,baseline,b'')
    dest=src/"out"
    subprocess.run([cli,"--native","build",entry,"--aot","-o",dest],cwd=src,env=env,check=True,timeout=900)
    assert entry.read_bytes()==raw
    for file in (oracle/"tomli").glob("*.py"):
        assert file.read_bytes()==(pkg/file.name).read_bytes()
    receipt=provenance(dest,dest/"entry.dist"/"entry",runtime_sha)
    print(label,"ILC provenance",json.dumps(receipt,sort_keys=True),flush=True)
    dist=(dest/"entry.dist").rename(root/("搬迁 "+label))
    shutil.rmtree(src)
    paths=list(dist.rglob("*"))
    for p in paths:
        assert not (p.is_symlink() or p.suffix in {".py",".pyc"} or 'libpython' in p.name.lower())
    layout=json.loads((dist/"internal"/".ryupy-layout.json").read_bytes())
    manifest=json.loads((dist/"internal"/"ryupy-artifact.json").read_bytes())
    assert (layout["entry_kind"], layout["entry"], manifest["kind"], manifest["target"]["rid"]) == (
        "native_aot","entry","ryupy-native-aot-artifact","linux-x64")
    binary=dist/"entry"
    assert digest(binary)==receipt["elf_sha256"]
    header=binary.read_bytes()[:20]
    assert header[:6]==b"\x7fELF\x02\x01" and header[18:20]==b"\x3e\x00"
    print(label,"directory_bytes",sum(p.stat().st_size for p in paths if p.is_file()),flush=True)
    return binary

def launch(cmd,cwd,inp,expected,native):
    env=dict(CLEAN,HOME=str(cwd))
    if native: env.update(PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid")
    with tempfile.TemporaryFile() as stdin, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        stdin.write(inp);stdin.seek(0)
        start=time.monotonic_ns()
        p=subprocess.Popen(cmd,cwd=cwd,env=env,stdin=stdin,stdout=out,stderr=err)
        pid,status,ru=os.wait4(p.pid,0)
        elapsed=time.monotonic_ns()-start
        p.returncode=os.waitstatus_to_exitcode(status)
        err.seek(0);out.seek(0)
        got=out.read(len(expected)+1)
        error=err.read(1024)
        if pid!=p.pid or status!=0 or error or got!=expected:
            raise RuntimeError((str(cmd),status,error,H(got),H(expected)))
        return dict(user_us=round(ru.ru_utime*1e6),sys_us=round(ru.ru_stime*1e6),wall_ns=elapsed,
                    exit=0,stdout_bytes=len(got),stdout_sha=H(got),empty_stderr=True)

def execute(root):
    _,control,exe,runtime_sha=sys.argv
    cli=Path(exe).resolve(strict=True)
    print("release CLI",digest(cli),"runtime",runtime_sha,flush=True)
    for cp,version in [(control,"3.9.25"),(sys.executable,"3.12.13")]:
        assert subprocess.check_output([cp,"-IBS","-c","import sys;print(sys.implementation.name,sys.version.split()[0])"],env=CLEAN).strip()==("cpython "+version).encode()
    oracle=root/"reference"
    oracle.mkdir()
    name="tomli"
    fetch(oracle,name)
    source=Path("Cargo.lock").read_bytes()
    assert len(source)==36646 and H(source)==INPUT
    parsed=tomllib.loads(source.decode())
    assert len(parsed["package"])==162
    baseline=(repr(parsed)+"\n").encode()
    assert len(baseline)==35601 and H(baseline)==OUTPUT
    (oracle/"Cargo.lock").write_bytes(source)
    orig=oracle/"entry.py"
    raw=b'import tomli\nwith open("Cargo.lock", "rb") as stream:\n    print(tomli.load(stream))\n'
    orig.write_bytes(raw)
    repeated='import tomli\ncount = int(input())\nfor step in range(count):\n    with open("Cargo.lock", "rb") as stream:\n        print(tomli.load(stream))\n'
    driver=oracle/"repeat.py"
    driver.write_text(repeated)
    print("application",H(raw),"repeated",H(repeated.encode()),"input",INPUT,"output",OUTPUT,flush=True)
    assert H(raw)=="2c0f3774c0a0a81df696a33dae6515dc818ecc4e2e2be362386c2b42ae946ccb"
    assert H(repeated.encode())=="8eac3e1e6dd6c8e707c61d3c82a35016bb0861c095f67da1de7f9de6c0a55642"
    for cp in (sys.executable,control):
        for path,inp in [(orig,b""),(driver,b"1\n")]:
            launch([cp,"-BS",path],oracle,inp,baseline,False)
    native={}
    data_cwd=root/"data_cwd"
    data_cwd.mkdir()
    (data_cwd/"Cargo.lock").write_bytes(source)
    for k,path,inp in [(0,orig,b""),(1,driver,b"1\n")]:
        binary=build(root,str(k),oracle,path.read_bytes(),cli,runtime_sha,inp,baseline)
        native[k]=(binary,digest(binary))
        print("moved",k,launch([binary],data_cwd,inp,baseline,True),flush=True)
    assert native[0][1]!=native[1][1]
    assert list(data_cwd.iterdir())==[data_cwd/"Cargo.lock"] and digest(data_cwd/"Cargo.lock")==INPUT

    core=min(os.sched_getaffinity(0))
    os.sched_setaffinity(0,{core})
    points=[snapshot(core)]
    time.sleep(.25)
    points.append(snapshot(core))
    check(points,core)
    print("initial screen",json.dumps(points),flush=True)
    blocks=[]
    for k,order in enumerate(ORDER):
        result={}
        for d in order:
            expected=baseline*(d*N or 1)
            inp=f"{d*N}\n".encode() if d else b''
            entry=driver if d else orig
            row={}
            for label in label_order(k,d):
                is_r=label.upper()=="R"
                cmd=[native[int(bool(d))][0]] if is_r else [sys.executable,"-BS",entry]
                cell=launch(cmd,data_cwd if is_r else oracle,inp,expected,is_r)
                row[label]=cell
                print("unscored",N,k,d,label,json.dumps(cell),flush=True)
                points.append(snapshot(core))
                check(points,core)
                if cell['user_us']>15000000:
                    print("Rejected joint precision at fixed dose",k,d,label,flush=True)
                    return
            result[d]=row
        blocks.append(result)
        print("block snapshot",k,json.dumps(points[-1]),flush=True)
        assert all(digest(binary)==sha for binary,sha in native.values())
        assert orig.read_bytes()==raw and driver.read_bytes()==repeated.encode()
        assert list(data_cwd.iterdir())==[data_cwd/"Cargo.lock"] and digest(data_cwd/"Cargo.lock")==INPUT

        for a in LABELS:
            u=[result[d][a]["user_us"] for d in range(4)]
            if min(u)<20000 or min(u[2]-u[1],u[3]-u[2])<500000:
                print("Rejected exposure or increment",k,a,flush=True)
                return
    print(pilot(blocks), "no A/A, no score",flush=True)

if __name__=="__main__":
    assert __debug__
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        execute(Path(tmp))
