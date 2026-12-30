"""原 UTOS 同步 TCP 诊断：真实进程、socket 所有权、HTTP 字节和持久数据库；无业务替身。"""
import hashlib,http.client,json,os,pathlib,re,signal,socket,sqlite3,subprocess as sp,sys,time
P=pathlib.Path
WORK=P(os.environ['WORKROOT']).resolve()
UP=P(os.environ['UPSTREAM']).resolve()
PROOF=WORK/'receipts'
SOURCE='b10e248bb48e8b4476b3761b64bc8566fbe9bd7c'
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):return H(p.read_bytes())
def dump(n,v):(PROOF/(n+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
def read(n):return json.loads((PROOF/(n+'.json')).read_text())
def run(cmd,cwd,env=None,timeout=240):
    return sp.run([str(x) for x in cmd],cwd=cwd,env=env,capture_output=True,timeout=timeout)
def good(cmd,cwd,env=None,timeout=240):
    r=run(cmd,cwd,env,timeout);assert r.returncode==0,(cmd,r.stdout,r.stderr);return r.stdout
def env_clean():
    e={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','RYUPY_','LD_','DYLD_','VIRTUAL_ENV','CONDA_PREFIX')) and not k.lower().endswith('_proxy')}
    e.update(PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONHASHSEED='0',PYTHONDONTWRITEBYTECODE='1',PYTHON_COLORS='0',TZ='UTC',LC_ALL='C.UTF-8',NO_PROXY='127.0.0.1,localhost')
    return e
def inventory():
    assert good(['git','rev-parse','HEAD'],UP).decode().strip()==SOURCE
    rows={}
    for record in good(['git','ls-tree','-rz','--full-tree','HEAD'],UP).split(b'\0')[:-1]:
        hdr,name=record.split(b'\t',1);mode,kind,oid=hdr.decode().split()
        rel=name.decode('utf8');q=pathlib.PurePosixPath(rel)
        assert not q.is_absolute() and q.as_posix()==rel and '..' not in q.parts and kind=='blob' and mode in ('100644','100755'),record
        path=UP/rel
        assert path.is_file() and not path.is_symlink(),rel
        b=path.read_bytes()
        assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==oid,rel
        assert not b.startswith(b'version https://git-lfs.github.com/spec/v1\n'),rel
        rows[rel]={'blob':oid,'mode':mode,'size':len(b),'sha256':H(b)}
    return rows
def verify_source():
    assert inventory()==read('source-tree')['files'],'official project tracked bytes changed'
def save_process(label,p,out,err):
    a=out.read_bytes();b=err.read_bytes()
    (PROOF/(label+'.stdout.raw')).write_bytes(a);(PROOF/(label+'.stderr.raw')).write_bytes(b)
    r={'pid':p.pid,'exit':p.returncode,'stdout_bytes':len(a),'stderr_bytes':len(b),'stdout_sha256':H(a),'stderr_sha256':H(b)}
    print('UTOS_PROCESS',label,r,b.decode('utf8','replace')[-12000:],flush=True)
    return r
def listener(port,pgid):
    # 真 listener inode 与本次进程组实际fd核销；绝不把异常占用端口当健康。
    target='0100007F:'+format(port,'04X')
    inodes=set()
    for line in P('/proc/net/tcp').read_text().splitlines()[1:]:
        a=line.split()
        if a[1]==target and a[3]=='0A':inodes.add(a[9])
    if not inodes:return None
    owners=[]
    for row in P('/proc').iterdir():
        if not row.name.isdigit():continue
        try:
            s=(row/'stat').read_text().rsplit(') ',1)[1].split()
            if int(s[2])!=pgid:continue
            for fd in (row/'fd').iterdir():
                try:link=os.readlink(fd)
                except (FileNotFoundError,PermissionError):continue
                m=re.fullmatch(r'socket:\[(\d+)\]',link)
                if m and m[1] in inodes:owners.append((int(row.name),m[1],str(fd)))
        except (FileNotFoundError,ProcessLookupError,PermissionError):continue
    assert len(inodes)==1 and owners,('unowned loopback listener',target,inodes,owners)
    pids=set(x[0] for x in owners);assert len(pids)==1,owners
    return {'pid':next(iter(pids)),'inode':next(iter(inodes)),'fds':[x[2] for x in owners],'ip':'127.0.0.1','port':port}
def port_free():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1',0));return s.getsockname()[1]
def start(label,command,cwd,dbdir,extra=None,timeout=240):
    assert dbdir.is_dir()
    port=port_free();e=env_clean();e.pop('PORT',None);e.update(UTOS_HOST='127.0.0.1',UTOS_PORT=str(port),UTOS_DATA_DIR=str(dbdir))
    if extra:e.update(extra)
    out=WORK/(label+'.out');err=WORK/(label+'.err')
    with out.open('wb') as a,err.open('wb') as b:
        p=sp.Popen([str(x) for x in command],cwd=cwd,env=e,stdout=a,stderr=b,start_new_session=True)
    try:
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            if p.poll() is not None:
                return p,None,out,err,save_process(label,p,out,err)
            owned=listener(port,p.pid)
            if owned:
                print('UTOS_OWNED_LOOPBACK',label,owned,flush=True);dump(label+'-listener',owned)
                return p,owned,out,err,None
            time.sleep(.05)
        raise RuntimeError(('listener timeout',label))
    except BaseException:
        if p.poll() is None:os.killpg(p.pid,signal.SIGTERM);p.wait(timeout=20)
        save_process(label,p,out,err)
        raise
def stop(label,p,owned,out,err):
    current=listener(owned['port'],p.pid)
    assert p.poll() is None and current is not None and current['pid']==owned['pid'] and current['inode']==owned['inode'],(label,'actual listener changed')
    os.kill(owned['pid'],signal.SIGINT)
    try:p.wait(timeout=30)
    except sp.TimeoutExpired:
        os.killpg(p.pid,signal.SIGTERM);p.wait(timeout=15)
        save_process(label,p,out,err)
        raise RuntimeError(('graceful original lifecycle failed',label))
    r=save_process(label,p,out,err)
    assert listener(owned['port'],p.pid) is None,(label,'socket remained after exit')
    assert p.returncode==0,(label,r)
    return r
ASSETS=['index.html','styles/base.css','styles/layout.css','styles/components.css','styles/login.css','scripts/main.js','scripts/api.js','scripts/state.js','scripts/render.js']
def asset_bytes():
    return {n:(UP/'app/frontend'/n).read_bytes() for n in ASSETS}
def asset_content_type(headers,expected=None):
    values=[v for n,v in headers if n.lower()=='content-type']
    assert len(values)==1 and values[0],('expected exactly one nonempty Content-Type',values)
    if expected is not None:assert values[0]==expected,('Content-Type mismatch',values[0],expected)
    return values[0]
def mime_provenance(cp,label,version):
    code="""import sys,mimetypes,posixpath,genericpath,pathlib,hashlib,json
mods={}
for m in (mimetypes,posixpath,genericpath):
    p=pathlib.Path(m.__file__);b=p.read_bytes()
    mods[m.__name__]=dict(source=str(p),origin=m.__spec__.origin,sha256=hashlib.sha256(b).hexdigest(),blob=hashlib.sha1(b'blob '+str(len(b)).encode()+bytes([0])+b).hexdigest())
print(json.dumps(dict(version=sys.version.split()[0],modules=mods,knownfiles=[dict(path=n,sha256=hashlib.sha256(pathlib.Path(n).read_bytes()).hexdigest() if pathlib.Path(n).is_file() else None) for n in mimetypes.knownfiles])))
"""
    r=run([cp,'-IBS','-c',code],WORK,env_clean())
    (PROOF/(label+'.stdout.raw')).write_bytes(r.stdout);(PROOF/(label+'.stderr.raw')).write_bytes(r.stderr)
    assert r.returncode==0 and not r.stderr,(label,r.returncode,r.stderr)
    record=json.loads(r.stdout);assert record['version']==version
    dump(label,record);print('UTOS_MIME_PROVENANCE',label,record,flush=True)
    return record
def request(label,port,method,path,status,body=None,headers=None,expected_bytes=None,asset_headers=None):
    # 独立外部测试客户端；绝不作为 RyuPy 应用运行引擎。
    assert path.startswith('/') and not path.startswith('//')
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=30)
    h=dict(headers or {})
    data=None
    if body is not None:h['Content-Type']='application/json';data=json.dumps(body).encode()
    try:
        c.request(method,path,body=data,headers=h)
        r=c.getresponse();payload=r.read()
        headers_received=list(r.getheaders())
    finally:c.close()
    (PROOF/(label+'.body.raw')).write_bytes(payload)
    rec={'method':method,'path':path,'status':r.status,'reason':r.reason,'headers':headers_received,'body_sha256':H(payload),'bytes':len(payload)}
    dump(label+'-http',rec)
    assert r.status==status,(label,rec,payload[:300])
    if expected_bytes is not None:
        assert payload==expected_bytes,(label,'original static bytes wrong')
        value=asset_content_type(headers_received)
        if asset_headers is not None:asset_headers[path]=value
    print('UTOS_HTTP',label,r.status,len(payload),H(payload),flush=True)
    return payload
def obj(*a,**kw):return json.loads(request(*a,**kw))
def schedule(payload):
    t=payload['latestTimetable'];assert t['score']==96 and t['hard_conflicts']==0 and t['unplaced_count']==0
    placed=[e for e in t['entries'] if e['status']=='placed']
    assert len(placed)==15 and len(t['entries'])==15
    for field in ('teacher_id','section_id','room_id'):
        assert len({(e[field],e['timeslot_id']) for e in placed})==15
    assert all(e['day']!='Friday' and e['room_capacity']>=e['section_size'] for e in placed)
    assert all(e['room_code']=='B-110' for e in placed if e['course_code'] in ('DB-210','ML-330'))
    assert sum(e['used_slots'] for e in payload['reports']['room_utilization'])==15
    assert sum(e['assigned_sessions'] for e in payload['reports']['teacher_load'])==15
    assert re.fullmatch(r'Generated draft \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}',t['name'])
    assert re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}',t['created_at'])
    # 真实时间字段原样另存，业务所有其它字段独立比较。没有把两份raw说成字节一致。
    stable={k:v for k,v in t.items() if k not in ('name','created_at')}
    return {'table':stable,'reports':payload['reports']},{'name':t['name'],'created_at':t['created_at']}
def db_snapshot(label,db):
    assert db.is_file()
    with sqlite3.connect(db) as c:
        assert c.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
        assert c.execute('PRAGMA foreign_key_check').fetchall()==[]
        tables={x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        raw={};stable={}
        for table in sorted(tables):
            assert re.fullmatch(r'[a-z_]+',table)
            cur=c.execute('SELECT * FROM '+table+' ORDER BY id')
            names=[v[0] for v in cur.description];rows=[dict(zip(names,r)) for r in cur.fetchall()]
            raw[table]=rows
            stable[table]=[{k:v for k,v in row.items() if k!='created_at' and not (table=='timetable_versions' and k=='name')} for row in rows]
    assert len(raw['teachers'])==6 and raw['teachers'][-1]['name']=='Test Teacher' and raw['teachers'][-1]['department']=='Test Dept' and raw['teachers'][-1]['max_daily_load']==3
    assert len(raw['rooms'])==5 and len(raw['sections'])==4 and len(raw['courses'])==8
    assert len(raw['timetable_versions'])==1 and raw['timetable_versions'][0]['score']==96
    assert len(raw['timetable_entries'])==15 and all(e['status']=='placed' and e['locked']==0 for e in raw['timetable_entries'])
    dump(label+'-database-raw',raw)
    return stable
def exercise(label,command,cwd,asset_data,extra=None,timeout=240):
    dbdir=WORK/(label+'-data');dbdir.mkdir();db=dbdir/'utos.sqlite';assert not db.exists()
    p,own,out,err,exited=start(label+'-fresh',command,cwd,dbdir,extra,timeout)
    if exited:return {'first_wall':exited,'tcp':False}
    stable={};raw_times={};asset_types={}
    try:
        port=own['port']
        health=request(label+'-health',port,'GET','/api/health',200)
        assert json.loads(health)=={'ok':True,'service':'utos-backend'}
        stable['health']=H(health)
        boot=request(label+'-bootstrap',port,'GET','/api/bootstrap',200);d=json.loads(boot)
        md=d['masterData'];assert [len(md[k]) for k in ('teachers','rooms','sections','courses')]==[5,5,4,8] and d['latestTimetable'] is None
        stable['bootstrap']=H(boot)
        teacher_actor=next(x['id'] for x in md['users'] if x['role']=='teacher')
        denied=request(label+'-teacher-role-denied',port,'POST','/api/timetable/generate',403,headers={'X-User-Id':str(teacher_actor)})
        stable['teacher_role_denied']=H(denied)
        for name,b in asset_data.items():
            req='/' if name=='index.html' else '/'+name
            data=request(label+'-asset-'+name.replace('/','_'),port,'GET',req,200,expected_bytes=b,asset_headers=asset_types)
            stable['asset:'+name]=H(data)
        for path in ('/api/invalid-endpoint','/%2e%2e/backend/schema.sql'):
            payload=request(label+'-negative-'+('api' if path.startswith('/api') else 'path'),port,'GET',path,404)
            stable[path]=H(payload)
        generated=obj(label+'-generate',port,'POST','/api/timetable/generate',200,headers={'X-User-Id':'1'})
        v,t=schedule(generated);stable['generated']={'schedule':v,'versionId':generated['versionId'],'result':generated['result']};raw_times['generate']=t
        eid=generated['latestTimetable']['entries'][0]['id']
        stable['lock']=obj(label+'-lock',port,'PUT',f'/api/timetable/entry/{eid}/lock',200,headers={'X-User-Id':'1'})
        stable['unlock']=obj(label+'-unlock',port,'PUT',f'/api/timetable/entry/{eid}/unlock',200,headers={'X-User-Id':'1'})
        assert stable['lock']['success'] and stable['unlock']['success']
        teacher=obj(label+'-teacher',port,'POST','/api/master-data/teachers',201,body={'name':'Test Teacher','department':'Test Dept','max_daily_load':3},headers={'X-User-Id':'1'})
        assert teacher['success'];stable['teacher']=teacher
        latest=obj(label+'-latest',port,'GET','/api/timetable/latest',200);v,t=schedule(latest);stable['latest']=v;raw_times['latest']=t
        assert stable['latest']['table']==stable['generated']['schedule']['table']
    finally:
        stopped=stop(label+'-fresh',p,own,out,err)
    before=db_snapshot(label+'-before-restart',db)
    p,own,out,err,exited=start(label+'-restart',command,cwd,dbdir,extra,timeout)
    assert not exited,(label,'restart did not bind',exited)
    try:
        port=own['port']
        d=obj(label+'-restart-latest',port,'GET','/api/timetable/latest',200)
        v,t=schedule(d);raw_times['restart']=t
        assert v==stable['latest'] and t==raw_times['latest']
        d=obj(label+'-restart-master',port,'GET','/api/master-data',200)
        assert len(d['teachers'])==6 and any(x['id']==stable['teacher']['id'] and x['name']=='Test Teacher' for x in d['teachers'])
        stable['restart_master']=d
    finally:
        restarted=stop(label+'-restart',p,own,out,err)
    after=db_snapshot(label+'-after-restart',db)
    assert before==after,(label,'restart database stable rows changed')
    stable['db']=after
    dump(label+'-semantic',stable);dump(label+'-dynamic-original',raw_times)
    print('UTOS_ACTUAL_BUSINESS',label,'15 placed; score96; actual TCP and restart',flush=True)
    assert len(asset_types)==len(asset_data)
    dump(label+'-asset-content-types',asset_types)
    return {'tcp':True,'semantic':stable,'dynamic':raw_times,'processes':[stopped,restarted],'asset_content_types':asset_types}
