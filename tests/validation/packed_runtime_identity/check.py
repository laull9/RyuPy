import hashlib,json,pathlib,subprocess as sp,os,shutil,sys
P=pathlib.Path
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
work=P(os.environ['WORKROOT']);receipts=work/'receipts';receipts.mkdir(exist_ok=True);harness=P(__file__).resolve().parent
def git(root,*a):return sp.check_output(['git',*a],cwd=root).decode().strip()
ts=work/'Reader';ts.mkdir()
(ts/'Program.cs').write_bytes((harness/'ReadRuntime.cs').read_bytes())
(ts/'Reader.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>')
sp.run(['dotnet','build','-c','Release','-o','out'],cwd=ts,check=True)
results={}
for arm,repo in [('stock',P(os.environ['STOCK_ROOT'])),('candidate',P(os.environ['CANDIDATE_ROOT']))]:
    expect='72aa23da344f6bd08b9663d7e0ab9a41af8a050b' if arm=='stock' else os.environ['PRODUCT']
    tree='63eae2d82557fdced51babdcb36d82a52eae8639' if arm=='stock' else os.environ['PRODUCT_TREE']
    assert git(repo,'rev-parse','HEAD')==expect and git(repo,'rev-parse','HEAD^{tree}')==tree and not git(repo,'status','--porcelain','--untracked-files=no')
    header=(repo/'crates/ryupy-driver/runtime_bundle_build.rs').read_bytes()
    source_manifest=git(repo,'ls-tree','-r','HEAD','runtime/RyuPy.Runtime','runtime/RyuPy.CPython','runtime/Directory.Build.props','crates/ryupy-driver/runtime_bundle_build.rs')
    (receipts/(arm+'-actual-source-tree.txt')).write_text(source_manifest)
    helper=repo/'runtime/RyuPy.Runtime/PyPackedLiteralTuple.cs'
    assert helper.is_file()==(arm=='candidate')
    sdk=sp.check_output(['dotnet','--version'],cwd=repo/'crates/ryupy-driver').decode().strip()
    assert sdk=='10.0.403'
    payload,=list((repo/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
    decl,=[x for x in payload.read_text().splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
    runtime=P(json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')))
    assert runtime.resolve()==(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve()
    out=receipts/(arm+'-RyuPy.Runtime.dll');shutil.copy2(runtime,out)
    assert H(out)==H(runtime)
    (receipts/(arm+'-runtime_payload.rs')).write_bytes(payload.read_bytes())
    sp.run([ts/'out/Reader',out,receipts/(arm+'-actual-runtime-metadata.json')],cwd=ts,check=True)
    (receipts/(arm+'-cargo-features.txt')).write_bytes(sp.check_output(['cargo','tree','--locked','-e','features','-p','ryupy-cli'],cwd=repo))
    info=json.loads((receipts/(arm+'-actual-runtime-metadata.json')).read_bytes())
    assert info['sha256']==H(runtime)
    result={'actual_sha':H(runtime),'actual_include_path':str(runtime),'product':expect,'tree':tree,'sdk':sdk,'runtime_bundle_source_sha':hashlib.sha256(header).hexdigest(),
            'helper_source_sha':H(helper) if helper.is_file() else None,'actual_helper_signatures':info['helper_signatures'],'mvid':info['mvid'],
            'debug':info['debug'],'document_count':len(info['documents']),'document_samples':info['documents'][:3]}
    print('ACTUAL_PACKED_RUNTIME_PREFLIGHT',arm,json.dumps(result,sort_keys=True),flush=True)
    results[arm]=result
(receipts/'summary.json').write_text(json.dumps(results,indent=2,sort_keys=True))
assert results['stock']['actual_sha']=='d2f9ad9938c6860e2b6fbf7b5f1cd068bf52e850d2b243bb682d92ffa003f6c7',results['stock']
assert results['candidate']['actual_sha']!=results['stock']['actual_sha'] and results['stock']['actual_helper_signatures']==[] and results['candidate']['actual_helper_signatures']==['00021C1D1C0E'],results
