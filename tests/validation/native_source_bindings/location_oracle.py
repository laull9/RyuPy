"""默认原生路径的真实普通项目对照；旧缺陷和旧拒绝均按实记录，不把试点开关带入。"""
from pathlib import Path,PurePosixPath
import hashlib,io,subprocess,tarfile,urllib.request

def pinned(repo,name,target):
    row,=[s.split('\t') for s in (repo/'tests/projects/lock.tsv').read_text().splitlines() if s.startswith(name+'\t')]
    data=urllib.request.urlopen(row[4],timeout=60).read();assert hashlib.sha256(data).hexdigest()==row[3]
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as t:
        hit,=[m for m in t if m.isfile() and m.name.endswith('/'+name+'/__init__.py')]; at=PurePosixPath(hit.name).parent
        for m in t.getmembers():
            p=PurePosixPath(m.name)
            if not(m.isfile() and p.is_relative_to(at)):continue
            tail=p.relative_to(at);assert '..' not in tail.parts and not tail.is_absolute()
            out=target/name/tail;out.parent.mkdir(exist_ok=True,parents=True);out.write_bytes(t.extractfile(m).read())
    (target/'entry.py').write_bytes((repo/'tests/projects/entries'/(name+'_sample.py')).read_bytes())
    print('LOCKED_ORIGINAL',name,row[3],flush=True)

def run(argv,cwd,env=None):
    p=subprocess.run(list(map(str,argv)),cwd=cwd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
