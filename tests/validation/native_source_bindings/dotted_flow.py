"""认证的普通点分有别名导入：新旧真实程序、两版解释器及移走来源的独立 AOT。"""
from pathlib import Path
import argparse,hashlib,importlib.util,os,shutil,tempfile
where=Path(__file__).with_name('location_oracle.py')
sp=importlib.util.spec_from_file_location('helpers',where);h=importlib.util.module_from_spec(sp);sp.loader.exec_module(h)
cases=('attributes','failure','orphancold','original','collision','colorama','wcwidth','consumer_colorama','consumer_wcwidth')
old_text={
 'attributes':"root\nmiddle\nleaf\nview <module 'harbor.bay.tip'> True True\ncached True True\n",
 'failure':"ready body\nbroken body\nload failed <module 'orbit.tools.ready'> old False\n",
 'orphancold':"leaf\n1 False True\ngot True\nmissing root 1\n",
 'original':"True True True\nTrue False True <module 'saffron.branch'>\nTrue 81\n",
}
def main():
 p=argparse.ArgumentParser()
 for key in ('repo','cli','cp39','cp312','pe'):p.add_argument(key,type=Path)
 p.add_argument('--old',action='store_true');p.add_argument('--only',choices=cases,action='append');p.add_argument('--jit-only',action='store_true');a=p.parse_args();repo=a.repo.resolve()
 for case in a.only or cases:
  with tempfile.TemporaryDirectory(prefix='ryu-hard-dotted-') as td:
   w=Path(td);src=w/'src'; consumer=case.startswith('consumer_');pkg=case.removeprefix('consumer_')
   if pkg in ('colorama','wcwidth'):
    src.mkdir();h.pinned(repo,pkg,src)
    if consumer:
     key='ansi' if pkg=='colorama' else 'table_wide'
     e=src/'entry.py';e.write_bytes(e.read_bytes()+f"\nimport sys,{pkg}\nimport {pkg}.{key} as cold\n{pkg}.{key}=None\nimport {pkg}.{key} as view\nprint('consumer',cold is sys.modules['{pkg}.{key}'],view is None)\n".encode())
   else:
    kind='attributes' if case=='collision' else case
    shutil.copytree(repo/('tests/fixtures/native_default_dotted_'+kind),src,ignore=shutil.ignore_patterns('__pycache__'))
    if case=='collision':(src/'harbor/bay/tip').mkdir()
   entry=src/'entry.py';cp=[h.run([py.resolve(),'-BS',entry],w) for py in (a.cp39,a.cp312)]
   assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(case,cp)
   ex=cp[0]
   if case=='collision' or a.old and case in old_text:ex=(0,old_text['attributes' if case=='collision' else case].encode(),b'')
   elif a.old and consumer:ex=(0,ex[1].replace(b'consumer True True',b'consumer True False'),b'')
   def inspect(pe):
    z=h.run(['dotnet',a.pe.resolve(),pe],w);assert z[0]==0 and not z[2],(case,z)
    rows=z[1].decode().splitlines();calls=[l.split()[1] for l in rows if l.startswith('ALIAS ')];seals={l.split()[1] for l in rows if l.startswith('SEAL ')}
    if a.old or case in ('collision','colorama','wcwidth'):assert not calls,(case,rows)
    else:
     needed=({'attributes':{'harbor.bay.tip'},'failure':{'orbit.tools.ready','orbit.tools.broken'},'orphancold':{'cairn.leaf'},'original':{'saffron.branch','saffron.zone.leaf'},'consumer_colorama':{'colorama.ansi'},'consumer_wcwidth':{'wcwidth.table_wide'}}[case])
     assert needed.issubset(calls),(case,needed,rows)
     for n in calls:
      parts=n.split('.');assert all('.'.join(parts[:i]) in seals for i in range(1,len(parts)+1)),(case,rows)
    return rows
   cli=a.cli.resolve();jit=h.run([cli,'--native','run',entry],w)
   assert jit==ex,(case,'jit',jit,ex)
   print('DOTTED_JIT',case,'CP',cp[0],'native',jit,'PE',inspect(src/'__pycache__/entry/internal/entry.dll'),flush=True)
   if a.jit_only:continue
   b=w/'out';q=h.run([cli,'--native','build',entry,'--onefile','-o',b],w)
   assert q[0]==0 and list(b.rglob('*.ilc.rsp')),(case,q)
   pe,=[v for v in (b/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
   operations=inspect(pe);assert not [f for f in (b/'entry.dist').rglob('*') if f.is_file() and (f.suffix in ('.py','.pyc') or 'libpython' in f.name.lower())]
   out=w/'搬迁';out.mkdir();app=out/'app';shutil.move(b/'entry.onefile/entry',app);shutil.rmtree(src);shutil.rmtree(b)
   empty=w/'empty';empty.mkdir();v=h.run([app],empty,dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace')))
   assert v==ex,(case,'AOT',v,ex)
   trace=[p.read_bytes().lower() for p in w.glob('trace.*')];assert sum(b'transferring control:' in p for p in trace)>=2 and not any(k in p for p in trace for k in (b'libcoreclr',b'libhostfxr',b'libpython',b'ryupy.cpython')) and not list(empty.iterdir())
   print('DOTTED_MOVED',case,v,operations,hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
