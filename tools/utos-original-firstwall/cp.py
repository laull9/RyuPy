"""先真实上游对象/完整树和两CP原测试，再独立模块入口、直接文件入口。"""
from common import *
PROOF.mkdir()
rows=inventory()
pins={
 'README.md':'fc1d4b1ac0c2d9e17590b7c1bdae7a829fc863ef','LICENSE':'e62ec04cdeece724caeeeeaeb6ae1f6af1bb6b9a',
 'requirements.txt':'c917e4b9442454a4ce6f1bf28ee1ba295fad87c0','runtime.txt':'32905d6e0f3d68fe99d84ce75dce841c95c33131',
 'Procfile':'c8a8d46db004b6189ed73c5a0a04c097540261fa','render.yaml':'5acae43f6847985ec3aaf1761d52241ccbc95127',
 'app/__init__.py':'176c80fdcaadd4196fe554610e7e28fb62b2cbfc',
 'app/backend/__init__.py':'76251c5a4eccca9a880dce1ad721b429a62ada17',
 'app/backend/repositories/__init__.py':'bdd0c41715a650f1c845b4ef0249b7ceee38fb8a',
 'app/backend/services/__init__.py':'9415f6b1344f793067613da9ae16c9c2a352fc4e',
 'app/backend/algorithms/__init__.py':'62c0619db88e9af588963125383e2c3efc0eebac',
 'app/backend/server.py':'388aca29c04cb6485706836721f7d93b34478b96',
 'app/backend/database.py':'1d9fa1e5daba54b0469dcbd13fe15c710973e6bd',
 'app/backend/schema.sql':'41fc14fea384ed8685ae0d8c6cfd6166b3d7a0e7',
 'app/backend/algorithms/timetable_solver.py':'05ae4c6248c2a7cb4d0435d945a4c2f9c274ead5',
 'app/backend/repositories/master_data.py':'2841e641c25be9b601de0177a7c7415601b3de24',
 'app/backend/repositories/system_repository.py':'1560472bea118931ceefaa91a623721ce93a5377',
 'app/backend/repositories/timetable_repository.py':'a67f846773b728dc351872f921ccad5fb1ef9f01',
 'app/backend/services/bootstrap_service.py':'ad4fbe6a7b6cc0ae58f3fff68e498bc65605322d',
 'app/backend/services/timetable_service.py':'dcb4a8a7b94d3e7ff22fef7201ff8a50a7b94e62',
 'app/backend/seed.py':'a96b4afa40cfc74558417dbee773eaa52ed95c5f','app/backend/migrate.py':'4b7034b25c79891a41fd3877f524ca3a40ab0f21',
 'tests/test_all_features.py':'5d64ad81270ce2458f77668ce3b04a216bdbc7ee','tests/test_integration.py':'ba7efe96be0854310358fb2f7cf2c182a6cd14e8','tests/test_solver.py':'0b92c4fa53f3c4538eb5c7c223bd6ed728b0e647',
 'app/frontend/index.html':'e4be9202965474b28320c540245cfa3b00ada88a',
 'app/frontend/styles/base.css':'71a0f5fe56e5ff88629ccf2cbfe787fd4de06c99','app/frontend/styles/layout.css':'a12152d6c4fd1357db1740997de011f9a469b1e8',
 'app/frontend/styles/components.css':'8a1c762d0b55b2338ede4c1ddc2121c230927918','app/frontend/styles/login.css':'ab4c9285c77e176f796fa6e8e83dd23cc06e0ea0',
 'app/frontend/scripts/main.js':'fc8e50e67a89de70222834f22943d2ba4cfadca5','app/frontend/scripts/api.js':'e3c77d8de8ebcdc7dfea9d0a0b2ce4bad2a0cfe2','app/frontend/scripts/state.js':'6e8b67a3189776929ccda561a3fc9d274e39893f','app/frontend/scripts/render.js':'fe8324c8e8403e900945c55e9a5e5beacbbdc8b6',
}
assert all(rows[n]['blob']==h for n,h in pins.items()), {n:(h,rows[n]['blob']) for n,h in pins.items() if rows[n]['blob']!=h}
assert (UP/'LICENSE').read_text().startswith('GNU GENERAL PUBLIC LICENSE\n                       Version 3, 29 June 2007')
assert all(not l.strip() or l.startswith('#') for l in (UP/'requirements.txt').read_text().splitlines())
assert (UP/'runtime.txt').read_text().strip()=='python-3.12.7'
assert (UP/'Procfile').read_text().strip()=='web: python -m app.backend.server'
actual_backend={n for n in rows if (n=='app/__init__.py' or n.startswith('app/backend/')) and n.endswith('.py')}
assert actual_backend=={n for n in pins if (n=='app/__init__.py' or n.startswith('app/backend/')) and n.endswith('.py')},actual_backend
assert {n for n in rows if n.startswith('app/frontend/')}=={'app/frontend/'+n for n in ASSETS}
assert not good(['git','status','--porcelain','--untracked-files=all'],UP)
tree=good(['git','rev-parse','HEAD^{tree}'],UP).decode().strip()
dump('source-tree',{'commit':SOURCE,'tree':tree,'files':rows,'preaudited':pins,'license':'GPL-3.0','backend_modules':sorted(actual_backend),'third_party_runtime_requirements':[],'declared_runtime':'3.12.7'})
print('UTOS_UPSTREAM_FROZEN',SOURCE,tree,'files',len(rows),'pins',len(pins),'backend',len(actual_backend),'license',rows['LICENSE']['sha256'],flush=True)
env=env_clean()
asset_data=asset_bytes();refs={}
for ver,cp in [('3.12.7',os.environ['CP127']),('3.12.13',sys.executable)]:
    assert good([cp,'-BS','-c','import sys,platform;print(sys.implementation.name,platform.python_version())'],UP,env).decode().strip()=='cpython '+ver
    dbdir=WORK/('upstream-tests-'+ver);dbdir.mkdir();e=dict(env,UTOS_DATA_DIR=str(dbdir),UTOS_HOST='127.0.0.1')
    p=run([cp,'-BS','-m','unittest','tests.test_solver','tests.test_integration','tests.test_all_features'],UP,e,600)
    label='cp-original-tests-'+ver
    (PROOF/(label+'.stdout.raw')).write_bytes(p.stdout);(PROOF/(label+'.stderr.raw')).write_bytes(p.stderr)
    raw=p.stderr.decode('utf8','replace')
    count=re.search(r'Ran (\d+) tests? in ',raw)
    print('UTOS_ORIGINAL_TESTS',ver,'exit',p.returncode,'count',count.group(1) if count else None,raw[-5000:],flush=True)
    assert p.returncode==0 and count and re.search(r'\nOK\s*$',raw),(ver,raw[-10000:])
    verify_source();assert not good(['git','status','--porcelain','--untracked-files=all'],UP)
    for mode,command in [('module',[cp,'-BSu','-m','app.backend.server']),('direct-file',[cp,'-BSu',UP/'app/backend/server.py'])]:
        label='cp-'+ver+'-'+mode
        result=exercise(label,command,UP,asset_data,timeout=45)
        assert result['tcp'],(label,result)
        refs[label]=result;dump('cp-oracles',refs)
        verify_source();assert not good(['git','status','--porcelain','--untracked-files=all'],UP)
        first=next(iter(refs.values()))
        assert result['semantic']==first['semantic'],(label,'actual independent CP semantic mismatch')
print('UTOS_CP_GATE_OK',len(refs),'original independent process pairs, real loopback and DB restart; not whole backend acceptance',flush=True)
