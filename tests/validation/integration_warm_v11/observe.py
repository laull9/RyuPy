"""调用未经更改的集成树原验收；只额外打印真实 PE 委托匹配，不改命令和结果。"""
import importlib.util,sys
from pathlib import Path
repo=Path(sys.argv.pop(1)).resolve()
where=repo/'tests/validation/native_source_bindings/qualification.py'
spec=importlib.util.spec_from_file_location('original_qualification',where);q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
old=q.run
def run(argv,cwd,env=None):
    result=old(argv,cwd,env)
    if str(argv[0])=='dotnet' and 'Inspect.dll' in str(argv[1]):
        print('PHYSICAL_PE',str(argv[2]),result[1].decode(),flush=True)
    return result
q.run=run;q.main()
