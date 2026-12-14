from pathlib import Path
import sys, hashlib, json, types
root, mode, variant = Path(sys.argv[1]),sys.argv[2],sys.argv[3]
owner=(root/'anyio/abc/_resources.py').resolve(strict=True)
ext=(root/'typing_extensions.py').resolve(strict=True)
sha=lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(owner.read_bytes())=='86b6f42d75201d2a778bc1ba5bc249721773297820d66d13f8beee7579afdb2d'
assert sha(json.dumps({'typing_extensions.py':sha(ext.read_bytes())},sort_keys=True).encode())=='b6534cb51be53cc23c5b319ca79ebc4acf4d0f74d71be11b3d0f824d47852e5e'
assert sha((root/'typing_extensions-4.16.0.dist-info/METADATA').read_bytes())=='b05084ca1d50879865178d9fff9fabeab61bdfb1f361bfbde95421ffc8f9be46'
assert 'typing_extensions' not in sys.modules
if mode=='with':sys.path.append(str(root))
events=[]
def watch(frame, event, arg):
    if frame.f_code.co_filename==str(owner) and event=='line' and frame.f_lineno in (8,9,11,13,16):
        events.append(frame.f_lineno)
    return watch
actual=sys.version_info
if variant=='rebound':
    import typing
    if mode=='with':import typing_extensions
    sys.version_info=(3,10,0,'final',0)
if variant!='clean':sys.settrace(watch)
module=types.ModuleType("resource_observation")
module.__file__=str(owner)
body=compile(owner.read_bytes(),str(owner),'exec',dont_inherit=True)
try:
    exec(body,vars(module))
except ModuleNotFoundError as e:
    assert e.name=='typing_extensions' and mode=='without' and sys.version_info < (3,11)
    print('MISSING',e.name,events)
else:
    expected='typing' if sys.version_info >= (3,11) else 'typing_extensions'
    assert module.Self is sys.modules[expected].Self
    if expected=='typing_extensions':
        assert Path(sys.modules[expected].__file__).resolve(strict=True)==ext
    assert module.AsyncResource.__abstractmethods__==frozenset({'aclose'})
    print('DEFINED',expected,'extension-loaded', 'typing_extensions' in sys.modules,events)
finally:
    sys.settrace(None)
    sys.version_info=actual
