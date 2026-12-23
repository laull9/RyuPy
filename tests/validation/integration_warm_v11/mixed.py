"""真实显式 Instance 与 Legacy 父/已暖子包；负控是原资格保持未授权，并非 CP 兼容正例。"""
import argparse,hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
def run(cmd,cwd,env=None):
 r=subprocess.run(list(map(str,cmd)),cwd=cwd,env=env,capture_output=True,timeout=600)
 return r.returncode,r.stdout,r.stderr
def main():
 p=argparse.ArgumentParser();[p.add_argument(k,type=Path) for k in ('repo','cli','cp39','cp312','inspector')];a=p.parse_args();repo=a.repo.resolve();cli=a.cli.resolve();il=a.inspector.resolve()
 with tempfile.TemporaryDirectory(prefix='v11-warm-mixed-') as temp:
  root=Path(temp);src=root/'src';shutil.copytree(repo/'tests/fixtures/native_default_warm_package',src,ignore=shutil.ignore_patterns('__pycache__'))
  # 单独的真实 Instance AOT 需要一个普通 def，原两正例没有修改，由原 harness 原样运行。
  counter=src/'counter.py';counter.write_bytes(counter.read_bytes()+b'\ndef current():\n    return attempt\n')
  entry=src/'entry.py';cp=[run([py.resolve(),'-BS',entry],root) for py in (a.cp39,a.cp312)]
  assert cp[0]==cp[1]==(0,b'1 False True\n2 True False\nTrue True\n',b''),cp
  old=(0,b'1 False True\n2 True True\nTrue True\n',b'')
  def inspect(file,instance):
   v=run(['dotnet',il,file],root);assert v[0]==0 and not v[2],v
   rows=v[1].splitlines()
   assert any(x.startswith(b'INSTANCE '+instance.encode()+b' ') for x in rows),(instance,v)
   assert not any(x.startswith(b'VERIFIED ') for x in rows),v
   return rows
  for target in ('counter','cairn','cairn.node'):
   result=run([cli,'--native','run',entry,'--instance-module',target],root)
   assert result==old,(target,cp,result)
   print('MIXED_JIT',target,inspect(src/'__pycache__/entry/internal/entry.dll',target),result,flush=True)
  manifest=root/'resources.json';manifest.write_text(json.dumps({'schema_version':1,'modules':[{'module':n,'files':[]} for n in ('counter','cairn','cairn.node')]}))
  bad=root/'bad';early=run([cli,'--native','build',entry,'--instance-module','cairn','--resources',manifest,'--onefile','-o',bad],root)
  assert early[0]!=0 and b'E0100' in early[2] and b'ModuleFile' in early[2] and not list(bad.rglob('*.ilc.rsp')),early
  print('MIXED_PACKAGE_AOT early E0100; no ILC',flush=True)
  out=root/'out';result=run([cli,'--native','build',entry,'--instance-module','counter','--resources',manifest,'--onefile','-o',out],root)
  assert result[0]==0 and list(out.rglob('*.ilc.rsp')),result
  pe,=[v for v in (out/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
  rows=inspect(pe,'counter')
  moved=root/'迁移';moved.mkdir();app=moved/'app';shutil.move(out/'entry.onefile/entry',app)
  shutil.rmtree(src);shutil.rmtree(out);shutil.rmtree(bad);manifest.unlink()
  empty=root/'empty';empty.mkdir(); env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(root/'trace'))
  got=run([app],empty,env);assert got==old,(cp,got)
  log=[v.read_bytes().lower() for v in root.glob('trace.*')];assert sum(b'transferring control:' in v for v in log)>=2 and not any(s in v for v in log for s in (b'libpython',b'libcoreclr',b'libhostfxr',b'ryupy.cpython'))
  assert not list(empty.iterdir())
  print('MIXED_ONEFILE real Instance counter / Legacy package; CP mismatch retained',rows,got,hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
