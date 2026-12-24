"""Collect exact frozen original source and entry for independent linked observation."""
from pathlib import Path
import sys,os,hashlib,shutil
from urllib.parse import urlparse
repo=Path.cwd()
sys.path.insert(0,str(repo/'tests'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
import fetch_projects
root=Path(os.environ['RYUPY_PACKAGE_EFFECTS_ROOT'])
(root/'receipts').mkdir(parents=True,exist_ok=True)
_,rows=load_inputs(repo)
locks={}
for line in (repo/'tests/projects/lock.tsv').read_text().splitlines():
    if line and not line.startswith('#'):
        n,v,fn,d,url=line.split('\t');locks[n,v]=(fn,d,url)
for pkg in ('wcwidth','tomli'):
    row,=[r for r in rows if r['id']==pkg]
    locked=root/'locked'/pkg
    (locked/'_dist').mkdir(parents=True)
    name,version=row['pypi'],row['version'];fn,digest,url=locks[name,version]
    assert row['deps']=='-' and urlparse(url).hostname=='files.pythonhosted.org'
    archive=locked/'_dist'/fn
    assert fetch_projects.download(url,archive)==digest
    fetch_projects.extract(archive,locked/(name+'-'+version))
    audit_sources(repo,locked,[row])
    roots=[Path(p) for p in source_dirs([row],locked)];assert len(roots)==1 and roots[0].is_relative_to(locked)
    src=roots[0]/name
    assert src.is_dir() and all(not p.is_symlink() for p in src.rglob('*'))
    case=root/'cases'/pkg
    shutil.copytree(src,case/name)
    entry=repo/'tests/projects'/row['entry']
    shutil.copy2(entry,case/entry.name)
    (case/'entry.txt').write_text(entry.name+'\n')
    lic=[p for p in (locked/(name+'-'+version)).rglob('*') if p.is_file() and p.name.upper().startswith(('LICENSE','COPYING'))]
    assert lic
    for i,p in enumerate(lic):shutil.copy2(p,root/'receipts'/(pkg+'-license-'+str(i)+'.txt'))
    print('ORIGINAL_LOCKED_PACKAGE',pkg,version,digest,entry.name,hashlib.sha256(entry.read_bytes()).hexdigest(),flush=True)

controls={
 'conditional_export':{'main.py':'from pkg import marker\nprint(marker)\n','pkg/__init__.py':'try:\n    from unknown_pub_probe import value\n    marker=value\nexcept ImportError:\n    pass\n'},
 'cycle_export':{'main.py':'from pkg import marker\nprint(marker)\n','pkg/__init__.py':'from pkg.child import marker\n','pkg/child.py':'from pkg import marker as upstream\nmarker=9\n'},
 'child_collision':{'main.py':'from pkg import member\nprint(member)\n','pkg/__init__.py':'member=42\nfrom pkg.member import value\n','pkg/member.py':'value=9\n'},
 'normal_export':{'main.py':'from pkg import member\nprint(member())\n','pkg/__init__.py':'from pkg.member import member\n','pkg/member.py':'def member():\n    return 9\n'}
}
for n,files in controls.items():
    c=root/'cases'/n;c.mkdir();(c/'entry.txt').write_text('main.py\n')
    for rel,source in files.items():
        p=c/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(source)

cap_controls={
    "cap_alias": {"main.py":"import sys\nimport math\nfrom helper import f\nsys.modules['own_alias_probe']=math\nprint(f())\n","helper.py":"def f():\n    return 1\n"},
    "cap_reflect":{"main.py":"import sys\nfrom helper import f\nprint(getattr(sys,'modules'), f())\n","helper.py":"def f():\n    return 1\n"},
    "cap_container":{"main.py":"import sys\nfrom helper import f\nx=[sys]\nprint(x[0].modules, f())\n","helper.py":"def f():\n    return 1\n"},
    "cap_module_arg":{"main.py":"import sys\nfrom helper import f\nprint(f(sys))\n","helper.py":"def f(x):\n    return x\n"},
    "cap_callback":{"main.py":"from helper import f\nprint(list(map(f,[1])))\n","helper.py":"import sys\ndef f(x):\n    return getattr(sys,'modules')\n"},
    "cap_native_member":{"main.py":"from sys import modules\nfrom helper import f\nprint(modules, f())\n","helper.py":"def f():\n    return 1\n"},
    "cap_format_traversal":{"main.py":"from helper import f\nprint('{x.__dict__}'.format(x=f))\n","helper.py":"def f():\n    return 1\n"},
    "cap_metadata_read":{"main.py":"from helper import f\nprint(__loader__, f())\n","helper.py":"def f():\n    return 1\n"},
    "cap_metadata_container":{"main.py":"from helper import f\nx=[__spec__]\nprint(x, f())\n","helper.py":"def f():\n    return 1\n"},
    "cap_metadata_rebind":{"main.py":"from helper import f\nprint(f())\n","helper.py":"__path__=['own-replaced-path']\ndef f():\n    return 1\n"},
    "cap_ordinary_control":{"main.py":"from helper import f\nprint('x={x}'.format(x=f(4)))\n","helper.py":"def f(x):\n    return x + 1\n"},
}
for name,files in cap_controls.items():
    c=root/'cases'/name;c.mkdir();(c/'entry.txt').write_text('main.py\n')
    for rel,source in files.items():
        p=c/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(source)

# Require a genuine non-core native registrar on each source authority control.
for name in cap_controls:
    p=root/'cases'/name/'main.py'
    p.write_text('from __future__ import division\n'+p.read_text())
