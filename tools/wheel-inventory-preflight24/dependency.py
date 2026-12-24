"""Audit only a disposable Cargo resolution; never alter the product tree remotely."""
import hashlib,json,os,pathlib,shutil,struct,subprocess,sys,tomllib,warnings,zipfile
P=pathlib.Path
source=P(sys.argv[1]);work=P(sys.argv[2]);probe_source=P(sys.argv[3]);work.mkdir(exist_ok=True)
lock=source/'Cargo.lock';before=tomllib.loads(lock.read_text())
deps='''zip = { version = "=9.10.1", default-features = false, features = ["deflate-flate2"] }
flate2 = { version = "=1.1.10", default-features = false, features = ["rust_backend"] }
csv = { version = "=1.4.0", default-features = false }
base64 = { version = "=0.22.1", default-features = false, features = ["alloc"] }
'''
target=source/'crates/ryupy-driver/Cargo.toml';target.write_text(target.read_text()+'\n# Test-only dependency resolution in disposable worktree.\n'+deps)
p=subprocess.run(['cargo','metadata','--format-version','1','--filter-platform','x86_64-unknown-linux-gnu'],cwd=source,capture_output=True)
print('CARGO_METADATA_EXIT',p.returncode,p.stderr.decode('utf-8','replace')[-4000:],flush=True);assert p.returncode==0
m=json.loads(p.stdout);after=tomllib.loads(lock.read_text())
allmeta=json.loads(subprocess.check_output(['cargo','metadata','--format-version','1','--locked'],cwd=source))
def keys(data):return {(r['name'],r['version'],r.get('source','')):r for r in data['package']}
a,b=keys(before),keys(after);added=sorted(set(b)-set(a));removed=sorted(set(a)-set(b))
nodes={n['id']:n for n in m['resolve']['nodes']};packages={v['id']:v for v in m['packages']}
selected={name:next(p for p in m['packages'] if p['name']==name and p['version']==version) for name,version in [('zip','9.10.1'),('flate2','1.1.10'),('csv','1.4.0'),('base64','0.22.1')]}
features={name:nodes[p['id']]['features'] for name,p in selected.items()}
assert set(features['zip'])=={'_deflate-any','deflate-flate2'},features['zip']
assert 'rust_backend' in features['flate2'] and not any(v in features['flate2'] for v in ['zlib','zlib-ng','zlib-ng-compat','zlib-rs']),features
assert not removed,removed
expected={('base64','0.22.1'),('bumpalo','3.20.4'),('cfg_aliases','0.2.2'),('constant_time_eq','0.6.2'),('csv','1.4.0'),('csv-core','0.1.13'),('js-sys','0.3.107'),('nix','0.32.0'),('typed-path','0.13.0'),('wasm-bindgen','0.2.130'),('wasm-bindgen-macro','0.2.130'),('wasm-bindgen-macro-support','0.2.130'),('wasm-bindgen-shared','0.2.130'),('zeroize','1.9.2'),('zeroize_derive','1.5.0'),('zip','9.10.1')}
assert {(name,version) for name,version,_ in added}==expected,added
new=[]
for name,version,src in added:
    found=[p for p in allmeta['packages'] if p['name']==name and p['version']==version]
    assert found and found[0].get('license'),(name,version)
    new.append({'name':name,'version':version,'checksum':b[name,version,src].get('checksum'),'license':found[0].get('license') if found else 'target not resolved','rust_version':found[0].get('rust_version') if found else None})
report={'selected':{name:{'version':p['version'],'license':p['license'],'rust_version':p['rust_version'],'features':features[name]} for name,p in selected.items()},'lock_added':new,'lock_removed':removed,'existing_flate2_reused':True,'lock_sha256':hashlib.sha256(lock.read_bytes()).hexdigest()}
(work/'workspace-Cargo.lock').write_bytes(lock.read_bytes())
(work/'dependency-resolution.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
print('WHEEL_DEPENDENCY_RESOLUTION',json.dumps(report,ensure_ascii=False),flush=True)
# Independently compile a tiny non-product program with the resolved exact dependencies.
probe=work/'probe';probe.mkdir();(probe/'src').mkdir()
(probe/'Cargo.toml').write_text('[package]\nname = "wheel-inventory-dependency-probe"\nversion = "0.0.0"\nedition = "2024"\n[dependencies]\n'+deps+'sha2 = "=0.10.9"\n')
(probe/'src/main.rs').write_bytes(probe_source.read_bytes());(probe/'Cargo.lock').write_bytes(lock.read_bytes())
# Cargo may prune unrelated workspace packages; the versions of the chosen readers remain exact.
p=subprocess.run(['cargo','run','--release','--',*sys.argv[4:]],cwd=probe,capture_output=True)
print('WHEEL_DEPENDENCY_PROBE_EXIT',p.returncode,p.stdout.decode('utf-8','replace'),p.stderr.decode('utf-8','replace')[-18000:],flush=True)
assert p.returncode==0
(work/'dependency-probe.stdout').write_bytes(p.stdout)
(work/'probe-Cargo.lock').write_bytes((probe/'Cargo.lock').read_bytes())

# Malformed copies of an actual wheel are never installed or extracted. Exercise strict
# dependency reader checks independently of RECORD a priori trust, entirely in test temp.
original=P(sys.argv[4]);binary=probe/'target/release/wheel-inventory-dependency-probe'
with zipfile.ZipFile(original) as z:
    first=next(x for x in z.infolist() if not x.is_dir() and x.file_size>32)
    first_data=z.read(first)
negdir=work/'archive-negative';negdir.mkdir()
copies={}
dup=negdir/'duplicate.whl';shutil.copyfile(original,dup)
with warnings.catch_warnings():
    warnings.simplefilter('ignore',UserWarning)
    with zipfile.ZipFile(dup,'a') as z:z.writestr(first.filename,first_data)
copies['duplicate']=(dup,'duplicate central name')
escape=negdir/'escape.whl';shutil.copyfile(original,escape)
with zipfile.ZipFile(escape,'a') as z:z.writestr('../escape',b'data')
copies['escape']=(escape,'unsafe archive path')
raw=bytearray(original.read_bytes());off=first.header_offset
assert raw[off:off+4]==b'PK\x03\x04'
n,extra=struct.unpack_from('<HH',raw,off+26)
assert raw[off+30:off+30+n]==first.filename.encode()
local=bytearray(raw);local[off+30]=ord('x') if local[off+30]!=ord('x') else ord('y')
p=negdir/'local-name.whl';p.write_bytes(local)
copies['local_name']=(p,'local name differs from central')
bad=bytearray(raw);point=off+30+n+extra+first.compress_size//2;bad[point]^=0x01
p=negdir/'payload-crc.whl';p.write_bytes(bad)
copies['payload_corrupt']=(p,None)
out=[]
for label,(path,expected) in copies.items():
    x=subprocess.run([binary,path],capture_output=True)
    err=x.stderr.decode('utf-8','replace')
    print('WHEEL_RUST_READER_NEGATIVE',label,x.returncode,err[-1500:],flush=True)
    assert x.returncode!=0 and (expected is None or expected in err),(label,err)
    out.append({'label':label,'exit':x.returncode,'stderr':err[-1500:]})
(work/'reader-negatives.json').write_text(json.dumps(out,sort_keys=True,indent=2)+'\n')
