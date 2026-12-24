import hashlib,json,os,pathlib,shutil,stat,subprocess,sys,signal,traceback
P=pathlib.Path;args=sys.argv[1:];cwd=P.cwd();real=os.environ['AUDIT_REAL_DOTNET'];audit=P(os.environ['AUDIT_CAPTURE']).resolve()
stage='launcher' if args[:2]==['publish','Launcher.csproj'] else 'pack' if args and P(args[0]).name=='Pack.dll' and '--stdin' in args[1:] else ''
if not stage:
    os.execv(real,[real,*args])
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def info(p):
    st=p.stat();assert p.is_file() and stat.S_ISREG(st.st_mode)
    return {'size':st.st_size,'sha256':digest(p)}
def footprint(root):
    n=0;logical=0;blocks={};regular=0;links=0
    for p in root.rglob('*'):
        st=p.lstat()
        if stat.S_ISLNK(st.st_mode):links+=1;continue
        if stat.S_ISREG(st.st_mode):
            n+=1;logical+=st.st_size;blocks[st.st_dev,st.st_ino]=st.st_blocks*512;regular+=st.st_blocks*512
    return {'files':n,'logical_file_bytes':logical,'allocated_file_blocks_by_unique_inode':sum(blocks.values()),'allocated_path_sum':regular,'symlink_paths_excluded':links}
def response(p):
    result={'path':str(p.relative_to(cwd)),'sha256':digest(p),'size':p.stat().st_size,'references':[],'direct_inputs':[],'output_objects':[]}
    raw=p.read_text(encoding='utf-8-sig')
    for line in raw.splitlines():
        line=line.strip()
        for prefix,key in [('-r:','references'),('-o:','output_objects')]:
            if line.startswith(prefix):
                name=line[len(prefix):].strip('"');path=P(name)
                if not path.is_absolute():path=cwd/path
                item={'path':str(path),'basename':path.name,'exists':path.is_file()}
                if path.is_file():item.update(info(path))
                result[key].append(item)
        if line and not line.startswith('-') and line.strip('"').endswith('.dll'):
            path=P(line.strip('"'));path=path if path.is_absolute() else cwd/path
            item={'path':str(path),'basename':path.name,'exists':path.is_file()}
            if path.is_file():item.update(info(path))
            result['direct_inputs'].append(item)
    return result
def observer_error():
    with (audit/'observer-errors.jsonl').open('a',encoding='utf-8') as f:
        print(json.dumps({'stage':stage,'traceback':traceback.format_exc()}),file=f)
prior=None
try:
    assert cwd.parent.resolve()==P(os.environ['TMPDIR']).resolve() and cwd.name.startswith('ryupy-onefile-'),cwd
    if stage=='launcher':
        p=cwd/'payload.br';assert p.is_file() and not p.is_symlink() and not (cwd/'payload.raw').exists()
        prior=info(p);expected=json.loads((audit/'pack.json').read_bytes())['payload'];assert prior==expected
except Exception:observer_error()
# Inherit actual stdio exactly. Audit failures are recorded outside, never change SDK status.
ret=subprocess.run([real,*args]).returncode
if ret<0:
    signal.signal(-ret,signal.SIG_DFL);os.kill(os.getpid(),-ret)
if ret!=0:sys.exit(ret)
try:
    if stage=='pack':
        packed=cwd/'payload.br';assert packed.is_file() and not packed.is_symlink() and not (cwd/'payload.raw').exists()
        row={'stage':'actual Pack.dll direct --stdin','args':args,'cwd_name':cwd.name,'payload':info(packed),'post_pack_tree':footprint(cwd)}
        assert not (audit/'payload.br').exists()
        shutil.copyfile(packed,audit/'payload.br');assert info(audit/'payload.br')==row['payload']
        (audit/'pack.json').write_text(json.dumps(row,indent=2))
    else:
        assert prior==info(cwd/'payload.br')
        shell=cwd/'publish/RyuPyOneFile';assert shell.is_file() and not shell.is_symlink()
        relevant=[]
        for p in sorted(cwd.rglob('*')):
            if p.is_file() and (p.name.endswith(('.ilc.rsp','.link.rsp','.o','.a','.dbg')) or (p.suffix=='.dll' and p.name in ('RyuPyOneFile.dll','Pack.dll'))):
                relevant.append({'path':str(p.relative_to(cwd)),**info(p)})
        responses=[response(p) for p in sorted(cwd.rglob('*.ilc.rsp'))]
        row={'stage':'actual Launcher.csproj publish','args':args,'cwd_name':cwd.name,'payload':prior,'actual_sdk_published_shell':info(shell),'responses':responses,'relevant_files':relevant,'post_publish_tree':footprint(cwd)}
        (audit/'launcher.json').write_text(json.dumps(row,indent=2))
except Exception:observer_error()
sys.exit(ret)
