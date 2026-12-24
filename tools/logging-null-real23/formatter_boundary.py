"""Actual identical full-cross diagnostic of historical Formatter.__class__ boundary.
No product edits. Separate supported formatter identity control is not original cross acceptance.
"""
import hashlib, json, os, re, runpy, shutil, subprocess, sys, tempfile
from pathlib import Path

checker=runpy.run_path(str(Path(__file__).with_name('check.py')))
source=runpy.run_path(str(Path(__file__).with_name('cross.py')))['SOURCE']
assert hashlib.sha256(source.encode('utf8')).hexdigest()=='2fda8ed37c770c73d3e9131973039f32b4fbb94d026e6dc60690b71e83692bb1'
observe=checker['observe']; digest=checker['digest']; provenance=checker['provenance']; verify_payload=checker['verify_payload']
cli=Path(sys.argv[1]); cp39=sys.argv[2]; runtime_sha=sys.argv[3]
arm=os.environ['ARM']
env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','RYUPY_'))}
env.update(NO_COLOR='1',LC_ALL='C.UTF-8')
with tempfile.TemporaryDirectory(dir=os.environ['RUNNER_TEMP']) as temp:
    root=Path(temp);src=root/'original';src.mkdir();entry=src/'entry.py'
    entry.write_text(source,encoding='utf8')
    assert digest(entry)=='2fda8ed37c770c73d3e9131973039f32b4fbb94d026e6dc60690b71e83692bb1'
    print('EXACT_ORIGINAL_CROSS_SOURCE',arm,digest(entry),flush=True)
    cp312=observe([sys.executable,'-BS',entry],src,env,None,arm+' original_cross CP312')
    observe([cp39,'-BS',entry],src,env,cp312,arm+' original_cross CP39')
    assert cp312[0]==0 and cp312[2]==b'' and b'formatter True True True\n' in cp312[1]
    prefix=cp312[1].split(b'formatter True True True\n',1)[0]
    expected=(1,prefix,b"AttributeError: 'Formatter' object has no attribute '__class__'\n")
    jit=observe([cli,'--native','run',entry],src,env,None,arm+' original_cross JIT')
    assert jit==expected,(arm,jit,expected)
    dest=src/'out'
    build=subprocess.run([cli,'--native','build',entry,'--onefile','-o',dest],cwd=src,env=env,capture_output=True,timeout=900)
    print(arm,'original_cross BUILD',build.returncode,build.stdout[-6000:],build.stderr[-6000:],flush=True)
    assert build.returncode==0,(arm,build.returncode,build.stderr)
    assert entry.read_text(encoding='utf8')==source
    receipt=provenance(dest,dest/'entry.dist'/'entry',runtime_sha,arm+'_original_cross',{'__main__'})
    dist=dest/'entry.dist'
    manifest=json.loads((dist/'ryupy-artifact.json').read_bytes())
    assert (manifest['kind'],manifest['target']['rid'])==('ryupy-native-aot-artifact','linux-x64')
    bundle=dest/'entry.onefile'
    assert not bundle.is_symlink() and list(bundle.iterdir())==[bundle/'entry']
    receipt.update(verify_payload(dist,bundle/'entry',src/'replay',env))
    print(arm,'same-source original_cross OneFile provenance',json.dumps(receipt,sort_keys=True),flush=True)
    moved=root/'新 位置';moved.mkdir();binary=(bundle/'entry').rename(moved/'entry')
    shutil.rmtree(src)
    assert not src.exists() and list(moved.iterdir())==[binary] and digest(binary)==receipt['launcher_sha256']
    cwd=root/'empty';cwd.mkdir(); scratch=root/'extract';scratch.mkdir()
    clean=dict(PATH='',HOME=str(cwd),TMPDIR=str(scratch),PYTHONHOME='/invalid',PYTHONPATH='/invalid',DOTNET_ROOT='/invalid',LC_ALL='C.UTF-8')
    actual=observe([binary],cwd,clean,None,arm+' original_cross moved OneFile')
    assert actual==expected,(arm,actual,expected)
    # Explicit stronger error-path loader witness: preserve complete exit/stdout/stderr.
    trace=root/'ld';trace.mkdir()
    audit=observe([binary],cwd,dict(clean,LD_DEBUG='files',LD_DEBUG_OUTPUT=str(trace/'open')),None,arm+' original_cross moved loader')
    assert audit==expected
    logs=sorted(trace.glob('open.*')); data=b''.join(p.read_bytes() for p in logs)
    assert len(logs)>=1 and b'transferring control:' in data
    assert not re.search(rb'libpython|ryupy[.]cpython|libcoreclr|libhostfxr',data,re.I)
    assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
    print('EXACT_HISTORICAL_FORMATTER_BOUNDARY',arm,'loader',len(logs),hashlib.sha256(data).hexdigest(),flush=True)

# Separate supported pre-existing contract. Never rewrite or claim the original red cross.
CONTROL="""import io
import logging
formatter=logging.Formatter('%(levelname)s|%(name)s|%(message)s')
sink=io.StringIO()
stream=logging.StreamHandler(sink)
stream.setFormatter(formatter)
logger=logging.getLogger('identity.formatter')
logger.setLevel(logging.INFO)
logger.propagate=False
logger.addHandler(stream)
print(type(formatter) is logging.Formatter, stream.formatter is formatter)
logger.warning('visible %s','x')
print(sink.getvalue().splitlines())
"""
checker['trial'](arm+'_formatter_type_control',cli,cp39,runtime_sha,{},CONTROL)
print('EXACT_FORMATTER_TYPE_CONTROL',arm,flush=True)
