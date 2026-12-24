"""Inject only a read-only linked-IR/emitted-PE observer in own scratch CI checkout."""
import hashlib,pathlib,subprocess as sp
p=pathlib.Path('crates/ryupy-driver/src/lib.rs')
s=p.read_bytes()
assert sp.check_output(['git','hash-object',str(p)]).strip()==b'e7037c4538f8f3b3e4fdfd7d59293d03fa166653'
assert not sp.check_output(['git','status','--porcelain','--untracked-files=no'])
anchor=b'    trace.mark("end", "emit", "-");\n    trace.mark("begin", "output-write", "-");'
insert=b'    if opts.aot { observe_native_representation(&linked, &bytes)?; }\n'
assert s.count(anchor)==1
s=s.replace(anchor,insert+anchor)
obs=pathlib.Path(__file__).with_name('observer.rs').read_bytes()
p.write_bytes(s+b'\n'+obs)
assert sp.check_output(['git','status','--porcelain','--untracked-files=no']).decode().splitlines()==[' M crates/ryupy-driver/src/lib.rs']
print('ACTUAL_TEST_ONLY_OBSERVER_SOURCE_SHA256',hashlib.sha256(p.read_bytes()).hexdigest())
