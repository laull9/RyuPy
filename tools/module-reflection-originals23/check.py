"""只诊断固定真实项目的原入口，不改任何项目业务代码或伪造 AOT 成功。"""
import hashlib,json,os,shutil,subprocess,sys,tarfile,tempfile,urllib.request
from pathlib import Path
repo=Path(__file__).resolve().parents[2]
cli=Path(sys.argv[1]); cp39=sys.argv[2]
projects={r[0]:r for line in (repo/"tests/projects/lock.tsv").read_text().splitlines() if line and not line.startswith("#") for r in [line.split("\t")]}
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
def run(args,cwd,slow=120):
 return subprocess.run(args,cwd=cwd,env=env,capture_output=True,stdin=subprocess.DEVNULL,timeout=slow)
def emit(p,mode,r):
 print("ORIGINAL_PROJECT",p,mode,r.returncode,"stdout-sha256",hashlib.sha256(r.stdout).hexdigest(),"stdout_bytes",len(r.stdout),"stderr",repr(r.stderr[:3500]),flush=True)
for name in ("six","attrs","networkx"):
 with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
  root=Path(tmp);_,version,archive_name,digest,url=projects[name]
  arc=root/archive_name
  with urllib.request.urlopen(url,timeout=90) as response,arc.open("wb") as dest:shutil.copyfileobj(response,dest)
  assert hashlib.sha256(arc.read_bytes()).hexdigest()==digest
  extracted=root/"payload";extracted.mkdir()
  with tarfile.open(arc) as tf: tf.extractall(extracted,filter="data")
  source,=extracted.iterdir(); source=source/"src" if (source/"src").is_dir() else source
  work=root/"original";work.mkdir()
  if name=="six":shutil.copy2(source/"six.py",work/"six.py")
  else:
   for directory in (["attr","attrs"] if name=="attrs" else ["networkx"]):shutil.copytree(source/directory,work/directory)
  entry=work/"entry.py";entry.write_bytes((repo/"tests/projects/entries"/(name+"_sample.py")).read_bytes())
  before={str(p.relative_to(work)):hashlib.sha256(p.read_bytes()).hexdigest() for p in work.rglob("*.py")}
  refs=[run([p,"-BS",entry],work) for p in (sys.executable,cp39)]
  assert refs[0].returncode==refs[1].returncode==0 and refs[0].stderr==refs[1].stderr==b""
  assert refs[0].stdout==refs[1].stdout
  emit(name,"CP3.9/3.12",refs[0])
  j=run([cli,"--native","run",entry],work);emit(name,"JIT",j)
  a=run([cli,"--native","build",entry,"--onefile","-o",work/"out"],work,900);emit(name,"OneFile-build",a)
  assert before=={p:hashlib.sha256((work/p).read_bytes()).hexdigest() for p in before},"project source mutated"
  if a.returncode==0:
   # 只有真正删源、移动单文件后才报告运行状态；这里不做完整 ILC/loader 认证，因此不能算验收。
   moved=root/"separate";moved.mkdir(); launcher=(work/"out"/"entry.onefile"/"entry").rename(moved/"entry")
   shutil.rmtree(work)
   assert list(moved.iterdir())==[launcher] and not work.exists()
   r=run([launcher],moved);emit(name,"relocated-observation-no-ILC-credit",r)
 print("ORIGINAL_PROJECT_AUDIT",name,"unchanged-input",flush=True)
