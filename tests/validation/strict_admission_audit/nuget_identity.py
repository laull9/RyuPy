"""对同一次官方 SDK restore 独立核 signed package content 与完整ZIP hash，非来源认证/静态可用性。"""
import base64,hashlib,json,os,pathlib,re,subprocess,sys,xml.etree.ElementTree as ET,zipfile
P=pathlib.Path
work=P(os.environ['WORKROOT']);top=work/'admit';receipts=work/'receipts';assetfile=top/'sdk-package-input.json'
assert assetfile.is_file()
root=P.cwd();harness=P(__file__).resolve().parent
helper=work/'nuget-hash-probe';helper.mkdir()
for name in ('NugetHash.csproj','Program.cs'):
    (helper/name).write_bytes((harness/name).read_bytes())
sdk=subprocess.check_output(['dotnet','--version'],cwd=helper).strip();assert sdk==b'10.0.403'
built=subprocess.run(['dotnet','build',helper/'NugetHash.csproj','-c','Release','-v','minimal'],cwd=helper,capture_output=True,timeout=120)
assert built.returncode==0,(built.stdout[-2000:],built.stderr[-2000:])
exe=helper/'bin/Release/net10.0/NugetHash.dll';assert exe.is_file()
def b64(s):
    if s.startswith('sha512-'):s=s.removeprefix('sha512-')
    assert len(base64.b64decode(s,validate=True))==64
    return s
a=json.loads(assetfile.read_text(encoding='utf-8-sig'));folders=list(map(P,a['packageFolders']))
deploy=json.loads((receipts/'actual-link-observation.json').read_text()) if (receipts/'actual-link-observation.json').is_file() else {}
accepted={};errors=[]
def dump():
    (receipts/'nuget-identity.json').write_text(json.dumps({'sdk':'10.0.403','packages':accepted,'errors':errors,'scope':'actual restore content and whole ZIP hashes separately; no upstream signatures/trusted static archive claim'},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for name,lib in a['libraries'].items():
    if not (name.lower().startswith('sqlitepclraw.') or name.lower().startswith('microsoft.data.sqlite')):continue
    try:
        assert lib['type']=='package'
        path,=[folder/lib['path'] for folder in folders if (folder/lib['path']).is_dir()]
        package,=path.glob('*.nupkg');hashfile,=path.glob('*.nupkg.sha512')
        actual=base64.b64encode(hashlib.sha512(package.read_bytes()).digest()).decode()
        archive=b64(hashfile.read_text(encoding='utf-8-sig').strip())
        metadata=b64(json.loads((path/'.nupkg.metadata').read_text(encoding='utf-8-sig'))['contentHash'])
        expected=b64(lib['sha512'])
        probe=subprocess.run(['dotnet',exe,package],cwd=helper,capture_output=True,timeout=60)
        assert probe.returncode==0,(probe.stderr[-2000:],probe.stdout[-2000:])
        official=b64(probe.stdout.decode('ascii').strip())
        with zipfile.ZipFile(package) as z:
            members=z.namelist()
            nuspec,=[i for i in members if i.endswith('.nuspec') and '/' not in i]
            xml=ET.fromstring(z.read(nuspec))
            meta=next(e for e in xml if e.tag.rsplit('}',1)[-1]=='metadata')
            fields={e.tag.rsplit('}',1)[-1]:dict(e.attrib) if e.attrib else e.text for e in meta
                    if e.tag.rsplit('}',1)[-1] in ('id','version','repository','license','licenseUrl','projectUrl')}
            entries=[i for i in members if re.search(r'(?:[.]a|[.]lib|[.]so(?:[.]\d+)*|[.]dylib|[.]dll)$',i,re.I)]
            same_rid=[i for i in entries if i.startswith('runtimes/linux-x64/native/')]
            rid_sha={i:hashlib.sha256(z.read(i)).hexdigest() for i in same_rid}
        target_native={}
        for target,items in a['targets'].items():
            if name not in items:continue
            info=items[name];picked=list(info.get('native',{}))
            rid={p:v for p,v in info.get('runtimeTargets',{}).items() if v.get('assetType')=='native'}
            if picked or rid:target_native[target]={'native':picked,'runtimeTargets':rid}
        record={'whole_archive_sha512':actual,'cache_archive_sha512':archive,'assets_content_sha512':expected,
                'cache_content_sha512':metadata,'sdk_actual_content_sha512':official,'signed_member_present':'.signature.p7s' in members,
                'whole_and_content_equal':actual==official,'nuspec_metadata':fields,'binary_members':entries,
                'target_native_inputs':target_native,'archives':[i for i in entries if i.lower().endswith(('.a','.lib'))],'linux_x64_native_sha':rid_sha}
        record['archive_verified']=actual==archive;record['content_verified']=official==expected==metadata
        accepted[name]=record
        print('SDK_PACKAGE_IDENTITY',name,json.dumps({k:v for k,v in record.items() if k!='binary_members'},ensure_ascii=False),flush=True)
        assert actual==archive and official==expected==metadata,(name,'archive or SDK content hash mismatch')
        assert record['signed_member_present'] or actual==official
    except BaseException as error:
        errors.append({'name':name,'error':str(error)[:1000]})
        dump()
assert 'Microsoft.Data.Sqlite/10.0.15' in accepted
assert 'SQLitePCLRaw.bundle_e_sqlite3/2.1.13' in accepted
native=[(name,p,digest) for name,record in accepted.items() for p,digest in record['linux_x64_native_sha'].items() if p.endswith('/libe_sqlite3.so')]
assert len(native)==1,native
if deploy:
    assert native[0][2]==deploy['runtime_native_sha256'],('selected real archive SQLite dynamic bytes differ from deployed',native)
dump()
assert not errors,errors
print('SDK_PACKAGE_SELECTED_DYNAMIC_LINUX_X64',native,'no static admission or signature verification claim',flush=True)
