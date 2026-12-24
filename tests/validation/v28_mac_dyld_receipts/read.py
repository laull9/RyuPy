"""Read only own prior exact macOS dyld receipts. No app execution."""
import hashlib,json,pathlib,re,sys,posixpath
p=pathlib.Path(sys.argv[1])
def H(b):return hashlib.sha256(b).hexdigest()
result={}
for ident,case in [('sqlite','q'),('pyfiglet','f')]:
    s=json.loads((p/(ident+'-summary.json')).read_bytes())
    assert s['source_removed'] and s['semantic_pass']
    for arm in s['arms']:
        label=arm['label']
        if 'negative' in label:continue
        assert arm['semantic_pass'] and arm['temp_empty'] and arm['after_inventory_unchanged']
        norm=p/(label+'-run');traced=p/(label+'-traced')
        normal=(norm/'stdout').read_bytes();original_err=(norm/'stderr').read_bytes()
        tstdout=(traced/'stdout').read_bytes();stderr=(traced/'stderr').read_bytes()
        status=json.loads((traced/'status.json').read_bytes())
        trace=(p/(label+'-loader.tsv')).read_bytes()
        assert trace==stderr and H(stderr)==status['stderr_sha']==arm['actual_loader']['trace_exit']['stderr_sha']
        assert status['exit']==0 and not original_err and normal==tstdout
        cplabel='seed' if ident=='sqlite' else 'main'
        for cp in ('3.9.25','3.12.13'):
            cpdir=p/(case+'-CP-'+cp+'-'+cplabel)
            assert (cpdir/'stdout').read_bytes()==normal and not (cpdir/'stderr').read_bytes()
            assert json.loads((cpdir/'status.json').read_bytes())['exit']==0
        loaded=[];delayed=[];unknown=[]
        for line in trace.decode('utf-8').splitlines():
            # Exact two independently actually observed dyld record forms.
            a=re.fullmatch(r'dyld\[(\d+)\]: <([0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12})> (/[^\r\n\t]+)',line)
            b=re.fullmatch(r'dyld\[(\d+)\]: move loaded to delayed: ([A-Za-z0-9_.$+ -]+)',line)
            if a:loaded.append((a[1],a[3],a[2]))
            elif b:delayed.append((b[1],b[2]))
            else:unknown.append(line)
        assert loaded, label
        forbidden=[x for x in [*loaded,*delayed] if re.search(r'libpython|python3[0-9]+\.dll|ryupy\.cpython|libcoreclr|coreclr\.dll|hostfxr',' '.join(x),re.I)]
        dest=arm['moved'];target=posixpath.join(dest,arm['entry_name']);temp=posixpath.join(posixpath.dirname(dest),'trace-tmp-'+label)
        def under(path,root):return posixpath.commonpath([path,root])==root
        target_pids={pid for pid,path,_ in loaded if path==target}
        allpids={pid for pid,_,_ in loaded}
        sqlite_rows=[(pid,path,uuid) for pid,path,uuid in loaded if posixpath.basename(path)=='libe_sqlite3.dylib']
        if arm['mode']=='standalone':
            expected=posixpath.join(dest,'internal','libe_sqlite3.dylib')
            child=set();same_parent=True
            # The target image is itself one genuine dyld load event.
            process_ok=len(allpids)==1 and target_pids==allpids
            lib_ok=(not sqlite_rows if ident!='sqlite' else len(sqlite_rows)==1 and sqlite_rows[0][1]==expected and sqlite_rows[0][0] in target_pids)
        else:
            inner=[(pid,path) for pid,path,_ in loaded if under(path,temp) and posixpath.basename(path)==arm['entry_name']]
            child={pid for pid,_ in inner}
            process_ok=len(allpids)==2 and len(target_pids)==len(child)==1 and not (target_pids&child) and target_pids|child==allpids
            same_parent=not sqlite_rows or (len(inner)==1 and posixpath.dirname(inner[0][1])==posixpath.dirname(sqlite_rows[0][1]))
            lib_ok=(not sqlite_rows if ident!='sqlite' else len(sqlite_rows)==1 and sqlite_rows[0][0] in child and under(sqlite_rows[0][1],temp) and same_parent)
        # Do not erase unknown lines or classify delayed images as positively loaded.
        report={'label':label,'same_original_raw_stdout_and_exit':True,'trace_sha':H(trace),'loaded_count':len(loaded),'delayed_count':len(delayed),'unknown_count':len(unknown),'unknown_examples':unknown[:10],'forbidden_events':forbidden,'pids':sorted(allpids),'target_image_pids':sorted(target_pids),'inner_image_pids':sorted(child),'actual_sqlite_rows':sqlite_rows,'real_process_identity':process_ok,'actual_sqlite_path':lib_ok,'qualified':not unknown and not forbidden and process_ok and lib_ok,'original_license_evidence':arm['package_license_evidence'],'old_gate_remains_red':True}
        print('V28_PRIOR_MAC_DYLD_READONLY',json.dumps(report,ensure_ascii=False,sort_keys=True),flush=True)
        result[label]=report
print('V28_PRIOR_MAC_DYLD_READONLY_FINAL',json.dumps({k:v['qualified'] for k,v in result.items()}),flush=True)
