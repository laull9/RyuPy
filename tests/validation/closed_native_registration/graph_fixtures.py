"""Unmodified original sources and frozen direct-call consumer bytes (not whole-package acceptance)."""
import hashlib
def H(data):return hashlib.sha256(data).hexdigest()
EXPECTED={
 'module_sieve':(12,'d4801d4fc6719d026b3e104ceae43635cb4a2dc88ec80f5acf1dd381dee3160b'),
 'module_bigint':(75,'81fd44612505e68e4274421d58d62edd0dedbefba431cfe3f52d0507781091cb'),
 'colorsys_direct':(627,'15fd993340588ece40b48c38c25f0ab6a6a33b7e547b9f313cca3b2a8fed3acb'),
 'nested_math':(25,'3e44f94a6d3fcc9e998ad0b158bf854142302d6ea705dd00ccc5b3330e90b22a'),
}
EDGES={
 'module_sieve':{'__main__':[('sieve','source')],'sieve':[]},
 'module_bigint':{'__main__':[('bigint','source')],'bigint':[]},
 'colorsys_direct':{'__main__':[('colorsys','source')],'colorsys':[]},
 'nested_math':{'__main__':[('bridge','source')],'bridge':[('sieve','source'),('math','native')],'sieve':[]},
}
def graph_cases(root):
    colorsrc=root/'crates/ryupy-driver/catalog/cpython-3.12.13/colorsys.py'
    assert H(colorsrc.read_bytes())=='65e3dfbf7bad61d4d7d7731a69dd7e75a347fd350d91327a51010a94e6fd2f1d'
    assert H((root/'tests/benchmarks/sieve.py').read_bytes())=='57550eb55b98dcdcfc9fd757e76f8ae8c449fed6cfbcd811df993e98603bcb1e'
    assert H((root/'tests/benchmarks/bigint.py').read_bytes())=='f12ff715cecd477f97de8382e9bd7cfa13674bef08c2727a8f03d36e94f0521e'
    entries={
     'module_sieve':{'main.py':b'import sieve\nprint(sieve.sieve(100000))\n','sieve.py':(root/'tests/benchmarks/sieve.py').read_bytes()},
     'module_bigint':{'main.py':b'import bigint\nprint(bigint.factorial(30))\n','bigint.py':(root/'tests/benchmarks/bigint.py').read_bytes()},
     'colorsys_direct':{'main.py':b'import colorsys\nfor r, g, b in [(0.0,0.0,0.0),(1.0,1.0,1.0),(0.5,0.5,0.5),(1.0,0.0,0.0),(0.0,1.0,0.0),(0.0,0.0,1.0)]:\n    print(colorsys.rgb_to_hsv(r,g,b), colorsys.rgb_to_hls(r,g,b), colorsys.rgb_to_yiq(r,g,b))\nfor h in [0.0,0.5,1.0]:\n    print(colorsys.hsv_to_rgb(h,1.0,1.0), colorsys.hls_to_rgb(h,0.5,1.0))\nprint(colorsys.yiq_to_rgb(0.0,0.0,0.0))\n','colorsys.py':colorsrc.read_bytes()},
     'nested_math':{'main.py':b'import bridge\nprint(bridge.tally(10000))\n','bridge.py':b'import sieve\nimport math\ndef tally(n):\n    return math.sqrt(float(sieve.sieve(n)))\n','sieve.py':(root/'tests/benchmarks/sieve.py').read_bytes()},
    }
    assert H(entries['module_sieve']['main.py'])=='9a8bdb4be08f1377057ff1d41531d7801e64ac1982ef44814e1d4a1bf0b6f79d'
    assert H(entries['module_bigint']['main.py'])=='b8b1986bcad1f5d773ebe8a587b528f885e2a50dc4831eb478b3fc0d006259ac'
    assert H(entries['colorsys_direct']['main.py'])=='b253a8e542352de7bec202445b7ee2359a02873c0d035d40056e3913c3f05d75'
    assert H(entries['nested_math']['main.py'])=='08e9e3bae698b864d10c75fb870da18e67bed84bb3c415a817b8ef58a3ab2036'
    assert H(entries['nested_math']['bridge.py'])=='639df0539886a2b9adb96a7c58d341f0987dbe49d85d3f160b890c6bc0717a22'
    return entries
def write_tree(root,files):
    for name,data in files.items():
        path=root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
def check_plan(case,plan,files):
    assert plan['schema_version']==2 and plan['source_domain']=='flat-hard-numeric-v2'
    assert len(plan['source_graph'])==len(files)
    assert plan['registrars']==(['core','math'] if case=='nested_math' else ['core'])
    names={n['module_id']:n['name'] for n in plan['source_graph']}
    got={}
    for n in plan['source_graph']:
        key='main.py' if n['name']=='__main__' else n['name']+'.py'
        assert H(files[key])==n['source_sha256']
        got[n['name']]=[(edge['binding'],edge['kind']) for edge in n['imports']]
        for edge in n['imports']:
            if edge['kind']=='source': assert names[edge['module_id']]==edge['binding']
            else:assert edge['registrar']==edge['binding']=='math'
    assert got==EDGES[case],(case,got,EDGES[case])
