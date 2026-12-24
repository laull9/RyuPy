import json,pathlib,os,errno
root=pathlib.Path(os.environ['CLASS_RECEIPT'])
for label in ('0-C','1-R'):
    p=root/(label+'-final.json')
    assert p.is_file()
    row=json.loads(p.read_text())
    code=row['sample_error_errno']
    print('ACTUAL_SAVED_FINAL',label,json.dumps(row,sort_keys=True),'errno_name',errno.errorcode.get(code,'none' if code==0 else 'unknown'))
    samples=[json.loads(x) for x in (root/(label+'-samples.jsonl')).read_text().splitlines()]
    assert len(samples)==row['samples']
    assert all(s['pid']==row['child_pid'] and s['seq']==i for i,s in enumerate(samples))
    print('ACTUAL_SAVED_SAMPLE_COUNT',label,len(samples),'keys',sorted(samples[0]) if samples else [])
    if samples:
        print('ACTUAL_SAVED_MAX_RAW_UNSCORED',label,json.dumps(max(samples,key=lambda s:s['Rss']),sort_keys=True))
    st=root/(label+'-stats.json')
    if st.is_file():
        d=json.loads(st.read_text())
        print('ACTUAL_SAVED_EXIT_STATS_RAW',label,{k:d[k] for k in ('alloc_bytes','heap_bytes','gc0','gc1','gc2','jit_methods')})
print('READ_ONLY_FAILURE_CLASSIFICATION no remeasure no new score no page composition claim')
