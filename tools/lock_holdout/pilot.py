"""CPython-only unscored feasibility. No historical data, R arm, or ratio."""
import hashlib, itertools, json, os
from pathlib import Path
import subprocess, sys, tarfile, tempfile
from urllib.request import urlopen
sys.path.insert(0,str(Path(__file__).resolve().parent))
from screen import snapshot, check, pilot

import tomllib, time
LOCK = "tomli\t2.0.1\ttomli-2.0.1.tar.gz\tde526c12914f0c550d15924c62d72abc48d6fe7364aa87328337a31007fe8a4f\thttps://files.pythonhosted.org/packages/c0/3f/d7af728f075fb08564c5949a9c95e44352e23dee646869fa104a3b2060a3/tomli-2.0.1.tar.gz"
INPUT = "a2986a20c470f67170296e72c3fc4a4c0eec02d22ddb4947ae4fedccb3ad63db"
OUTPUT = "91efa83416636846d201e17b4e41e1dc512e88ebfa18792f631a06cd5550a408"
LADDER = {"tomli": (192,)} # Prospective, single. No post-hoc revision.
CLEAN = dict(PATH="", LC_ALL="C.UTF-8", COLUMNS="80", NO_COLOR="1", PYTHONHASHSEED="0")
LABELS = "CRcr"  # screen.pilot expects four labels; C/c=CP312, R/r=CP39, never a RyuPy arm.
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

def invoke(exe, entry, inp, work, baseline):
    with tempfile.TemporaryFile() as stdin, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        stdin.write(inp); stdin.seek(0)
        p=subprocess.Popen([exe, "-BS", entry], cwd=work, env=CLEAN, stdin=stdin, stdout=out, stderr=err)
        pid, status, ru=os.wait4(p.pid,0)
        p.returncode=os.waitstatus_to_exitcode(status)
        assert pid == p.pid and status == 0 and err.tell() == 0
        out.seek(0)
        want=baseline if isinstance(baseline, bytes) else None
        if want is not None:
            assert out.read(len(want)+1)==want
        return round(ru.ru_utime*1e6), out.read() if want is None else None

def main():
    cp={"C":sys.executable,"R":sys.argv[1]}
    for arm, version in [('C','3.12.13'),('R','3.9.25')]:
        cmd=[cp[arm],"-IBS","-c","import sys;print(sys.implementation.name,sys.version.split()[0])"]
        assert subprocess.check_output(cmd,env=CLEAN).strip()==('cpython '+version).encode()
    core=min(os.sched_getaffinity(0))
    os.sched_setaffinity(0,{core})
    points=[snapshot(core)]
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        for name, ladder in LADDER.items():
            work=Path(tmp,name)
            work.mkdir()
            fetch(work,name)
            source=Path("Cargo.lock").read_bytes()
            assert len(source)==36646 and H(source)==INPUT
            parsed=tomllib.loads(source.decode())
            assert len(parsed["package"])==162
            baseline=(repr(parsed)+"\n").encode()
            assert len(baseline)==35601 and H(baseline)==OUTPUT
            (work/"Cargo.lock").write_bytes(source)
            orig=work/"entry.py"
            raw=b'import tomli\nwith open("Cargo.lock", "rb") as stream:\n    print(tomli.load(stream))\n'
            orig.write_bytes(raw)
            repeated='import tomli\ncount = int(input())\nfor step in range(count):\n    with open("Cargo.lock", "rb") as stream:\n        print(tomli.load(stream))\n'
            driver=work/"repeat.py"
            driver.write_text(repeated)
            print("application",H(raw),"repeated",H(repeated.encode()),"input",INPUT,"output",OUTPUT,flush=True)
            for exe in cp.values():
                invoke(exe,orig,b'',work,baseline)
                invoke(exe,driver,b'1\n',work,baseline)
            points.append(snapshot(core))
            check(points,core)
            for N in ladder:
                blocks=[]
                for k, order in enumerate(ORDER):
                    result={}
                    for d in order:
                        expected=baseline*(d*N or 1)
                        row={}
                        for label in label_order(k,d):
                            entry=driver if d else orig
                            inp=f"{d*N}\n".encode() if d else b''
                            user,_=invoke(cp[label.upper()],entry,inp,work,expected)
                            row[label]={"user_us":user}
                            points.append(snapshot(core)); check(points,core)
                        result[d]=row
                    blocks.append(result)
                    points.append(snapshot(core))
                    check(points,core)
                    print("unscored CP-only",name,N,k,json.dumps(result),flush=True)
                try:
                    decision=pilot(blocks)
                except ValueError as e:
                    decision=str(e)
                    print("CP precision rejected",name,N,decision,flush=True)
                else:
                    print("CP controls only cleared",name,N,decision,flush=True)
                    break
            assert H((work/"Cargo.lock").read_bytes())==INPUT
            assert orig.read_bytes()==raw and driver.read_bytes().decode()==repeated
    print("completed unscored CP-only preflight; no R, no speed ratio, no promotion",flush=True)

if __name__=="__main__":
    assert __debug__
    main()
