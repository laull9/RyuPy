import sys,pathlib,hashlib,json,subprocess
p=pathlib.Path(sys.argv[1]);tool=sys.argv[2]
for ident in ["binaryornot","wcwidth","control-reflection-refused","control-budget-refused"]:
    for arm in ["stock","default","packed"]:
        a=p/ident/arm; dll=a/'actual-entry.dll'; orig=json.loads((a/'actual-pe.json').read_bytes())
        assert hashlib.sha256(dll.read_bytes()).hexdigest()==orig['assembly_sha256']
        dest=a/'readonly-inspection-local.json';subprocess.run([tool,str(dll),str(dest)],check=True)
        j=json.loads(dest.read_bytes());assert j['assembly_sha256']==orig['assembly_sha256'] and j['instructions']==orig['instructions']
        calls=j['startup_calls'];print("ACTUAL_INSPECT_REGISTRAR_DISCRIMINATOR",ident,arm,j['assembly_sha256'],json.dumps(calls),flush=True)
        assert len(calls)==1 and calls[0]['op']=='call'
        assert calls[0]['target'] in ['RyuPy.Runtime.PySystem::Initialize','RyuPy.Runtime.PySystem::InitializeCompiledBase']
print("ROOT_PROFILE_EVIDENCE_ONLY_NO_QUALIFICATION")
