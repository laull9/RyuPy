import hashlib,os,shutil,subprocess,sys,tarfile,tempfile,urllib.request
from pathlib import Path
repo=Path(__file__).resolve().parents[2]; cli=Path(sys.argv[1])
r,=[x.split("\t") for x in (repo/"tests/projects/lock.tsv").read_text().splitlines() if x.startswith("networkx\t")]
_,version,archive_name,digest,url=r
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))};env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
 root=Path(tmp);arc=root/archive_name
 with urllib.request.urlopen(url,timeout=90) as u,arc.open("wb") as d:shutil.copyfileobj(u,d)
 assert hashlib.sha256(arc.read_bytes()).hexdigest()==digest
 with tarfile.open(arc) as tf: tf.extractall(root,filter="data")
 source=root/("networkx-"+version)
 assert "requires-python = '>=3.10'" in (source/"pyproject.toml").read_text()
 print("ORIGINAL_NETWORKX_CP39_OUTSIDE_DECLARED_RANGE",flush=True)
 work=root/"original";work.mkdir();shutil.copytree(source/"networkx",work/"networkx")
 entry=work/"entry.py";entry.write_bytes((repo/"tests/projects/entries/networkx_sample.py").read_bytes())
 original={str(p.relative_to(work)):hashlib.sha256(p.read_bytes()).hexdigest() for p in work.rglob("*.py")}
 def run(args):return subprocess.run(args,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=900)
 def out(label,r):
  print("ORIGINAL_NETWORKX",label,r.returncode,repr(r.stdout[:200]),r.stderr.decode(errors="replace")[:1000],flush=True)
 ref=run([sys.executable,"-BS",entry]);out("CP312",ref);assert ref.returncode==0 and not ref.stderr
 out("JIT",run([cli,"--native","run",entry]))
 a=run([cli,"--native","build",entry,"--onefile","-o",work/"out"]);out("OneFile-build",a)
 assert original=={p:hashlib.sha256((work/p).read_bytes()).hexdigest() for p in original}
 print("ORIGINAL_NETWORKX_UNCHANGED_INPUT",flush=True)
