import pathlib,json,sys,hashlib
p=pathlib.Path(sys.argv[1])
H=lambda x: hashlib.sha256(x.read_bytes()).hexdigest()
for ident in ['binaryornot','wcwidth']:
    rows={}
    for arm in ['stock','default','packed']:
        a=p/ident/arm
        inventory=json.loads((a/'dist-inventory.json').read_bytes());arch=json.loads((a/'actual-pe.json').read_bytes())
        assert H(a/'actual-entry.dll')==arch['assembly_sha256']
        receipts={f.name for f in a.iterdir()}
        marker=(a/'actual-packed-plan.txt').read_text() if arm=='packed' else None
        all_methods={r['name'] for r in arch['methods']}
        print('FINAL_ORIGINAL_INVENTORY',ident,arm,json.dumps(inventory,sort_keys=True))
        print('FINAL_ORIGINAL_ACTUAL_PE',ident,arm,arch['assembly_sha256'],len(arch['packed_calls']),arch['literal_static_fields'],sorted(receipts),'inspect-containing-methods',sorted(n for n in all_methods if 'inspect' in n.lower()))
        # Unknown plan is actual claim. A lack of inspect-named methods is not reflection absence evidence.
        if marker: print('FINAL_ORIGINAL_PLAN_HEADER',ident,marker.splitlines()[0])
        rows[arm]=inventory
    base=rows['stock']
    for arm in ['default','packed']:
        current=rows[arm];print('FINAL_ORIGINAL_INVENTORY_DIFF',ident,arm,json.dumps({'added':{k:current[k] for k in current.keys()-base.keys()},'missing':{k:base[k] for k in base.keys()-current.keys()},'changed':{k:[base[k],current[k]] for k in base.keys()&current.keys() if base[k]!=current[k]},'unchanged':sorted(k for k in base.keys()&current.keys() if base[k]==current[k])},sort_keys=True))
print("FINAL_NO_REEXEC_QUALIFICATION_UNCHANGED",json.loads((p/'summary.json').read_bytes()))
