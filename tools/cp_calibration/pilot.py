"""CPython-only unscored feasibility. No historical data, R arm, or ratio."""
import hashlib, itertools, json, os
from pathlib import Path
import subprocess, sys, tarfile, tempfile
from urllib.request import urlopen
sys.path.insert(0,str(Path(__file__).resolve().parent))
from screen import snapshot, check, pilot

LOCK = {"sortedcontainers":["sortedcontainers-2.4.0.tar.gz","25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88","https://files.pythonhosted.org/packages/e8/c4/ba2f8066cceb6f23394729afe52f3bf7adec04bf9ed2c820b39e19299111/sortedcontainers-2.4.0.tar.gz"],"tabulate":["tabulate-0.9.0.tar.gz","0095b12bf5966de529c0feb1fa08671671b3368eec77d7ef7ab114be2c068b3c","https://files.pythonhosted.org/packages/ec/fe/802052aecb21e3797b8f7902564ab6ea0d60ff8ca23952079064155d1ae1/tabulate-0.9.0.tar.gz"]}
ENTRY = {"sortedcontainers":["80e97651fc30814964599269ca202a626b6ed9d923d79de1c0e930f96138491a","d2d4fb2e49d5416a3500ed16822ffe3fd7b14f1736ee9d60a6745dcf3be85f45"],"tabulate":["00977b83256c2f95d931ac1699dd4f40bce89ad74eab89123e30092b0af378d0","95db25d24eea531e43aa75dcb084c7422afa0364d4e46ad15c45de813d45cf95"]}
FILES = {"sortedcontainers":"5ff5f92ee463bdeefb2b0b8942b0d44aed13f39e7d61ca28c106c09e3b8ced31","sortedcontainers.sorteddict":"cdae4b9c43593063c89ff25912bd12d2d0d77c4b3126c7c49da9e1ea52e54d93","sortedcontainers.sortedlist":"af003574cf1c7b4f5e6f60cc8cb39f1e88a4842c7f45f9399ee13f352b1faf72","sortedcontainers.sortedset":"e51236094246326d62837f9d85b3abcc397c68fa8378f92824f428ab444e4bb3","tabulate":"5f7af0a28fcd713b830c97388675945fa8c4950b05b58f8d187c900a5752d57d","tabulate.version":"4155698e74e8afddf29be4dbe98fd7b4bffaa6643732da0dcb743a234a3762a8"}
LADDER = {"tabulate": (4096,16384)}
CLEAN = dict(PATH="", LC_ALL="C.UTF-8", COLUMNS="80", NO_COLOR="1", PYTHONHASHSEED="0")
LABELS = "CRcr"  # screen.pilot expects four labels; C/c=CP312, R/r=CP39, never a RyuPy arm.
ORDER = ((0,1,3,2),(1,2,0,3),(2,3,1,0))
H = lambda b: hashlib.sha256(b).hexdigest()

def label_order(k,d):
    return ''.join(LABELS[(i+k+d)%4] for i in ORDER[0])

def fetch(root, name):
    file, sha, url = LOCK[name]
    src = root / file
    from urllib.error import URLError
    import time
    for attempt in range(3):
        try:
            with urlopen(url, timeout=12) as r:
                raw = r.read(4_000_001)
            break
        except (OSError, URLError) as error:
            print(name, "source transport", attempt+1, type(error).__name__, str(error), flush=True)
            if attempt==2:
                raise
            time.sleep(attempt+1)
    assert len(raw)<=4_000_000 and H(raw)==sha
    src.write_bytes(raw)
    captured=set()
    with tarfile.open(src) as tf:
        for mod, digest in FILES.items():
            if mod.split(".")[0]!=name: continue
            p=Path(*mod.split("."))
            p = p / "__init__.py" if mod==name else p.with_suffix(".py")
            entry, = [m for m in tf if m.name.endswith("/"+str(p))]
            assert entry.isfile() and 0<entry.size<1_000_000
            raw=tf.extractfile(entry).read()
            assert H(raw)==digest
            out=root/p
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(raw)
            captured.add(str(p))
    print(name, "verified originals", sorted(captured), flush=True)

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
            orig=work/(name+"_sample.py")
            raw=Path("tests/projects/entries",orig.name).read_bytes()
            assert H(raw)==ENTRY[name][0]
            orig.write_bytes(raw)
            lines=raw.decode().splitlines()
            assert lines[1].startswith("from ") and lines[2]==""
            repeated=lines[1]+'\ncount = int(input())\nfor iteration in range(count):\n'+''.join(
                ('    '+line if line else '')+'\n' for line in lines[3:])
            driver=work/"repeat.py"
            driver.write_text(repeated)
            _, baseline=invoke(cp["C"],orig,b'',work,None)
            assert H(baseline)==ENTRY[name][1]
            invoke(cp["R"],orig,b'',work,baseline)
            for exe in cp.values(): invoke(exe,driver,b'1\n',work,baseline)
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
            assert orig.read_bytes()==raw and driver.read_bytes().decode()==repeated
    print("completed unscored CP-only preflight; no R, no speed ratio, no promotion",flush=True)

if __name__=="__main__":
    main()
