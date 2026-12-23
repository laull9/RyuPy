"""只读重放仓库原 Windows 四进程门，区别包装回归、工作目录拼写与控制台编码。"""
import base64, concurrent.futures, hashlib, json, os, pathlib, re, shutil, subprocess as sp, tempfile, threading
P=pathlib.Path
root=P.cwd(); label=os.environ['ARM']; sha=os.environ['PRODUCT']
assert sp.check_output(['git','rev-parse','HEAD'],text=True).strip()==sha
top=P(tempfile.mkdtemp(prefix='job-',dir=os.environ['RUNNER_TEMP']))
direct=top/'direct';direct.mkdir()
shutil.copyfile(root/'runtime/RyuPy.OneFile/Fixture.cs',direct/'Program.cs')
(direct/'Fixture.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><RollForward>Major</RollForward><ImplicitUsings>enable</ImplicitUsings><PublishAot>true</PublishAot></PropertyGroup></Project>')
sp.run(['dotnet','publish','Fixture.csproj','-c','Release','-o',str(top/'ref')],cwd=direct,check=True,timeout=600)
ref=top/'ref/Fixture.exe';(ref.parent/'资源.txt').write_bytes('资源成功'.encode())
assert ref.is_file()
cmd=['cargo','test','--locked','--release','-p','ryupy-driver','--lib','onefile::tests::onefile_native_process','--','--exact','--ignored','--nocapture']
result=sp.run(cmd,capture_output=True,timeout=1000)
log=re.sub(r'\x1b\[[\d;]*m','',(result.stdout+result.stderr).decode('utf8','replace'))
print('ORIGINAL_TEST',label,result.returncode,log[-4000:],flush=True)
if result.returncode==0:
    assert 'onefile::tests::onefile_native_process ... ok' in log and '1 passed;' in log
    raise SystemExit(0)
assert '参数、资源或stdin不一致' in log and 'onefile::tests::onefile_native_process ... FAILED' in log
m=re.search(r'NativeAOT onefile 验收现场 (.+?)\r?\n',log); assert m
cwd=P(m.group(1));binary=cwd/'独立 单文件.exe'; assert binary.is_file()
env=dict(os.environ,PATH=''); env.pop('PYTHONPATH',None)
args=['space value','中文','','line\nbreak'];data=b'stdin\nbytes'
def run(exe):
    return sp.run([str(exe),*args],input=data,capture_output=True,cwd=cwd,env=env,timeout=90)
reference=run(ref);assert reference.returncode==37
raw=reference.stdout.replace(b'\r\n',b'\n');first,tail=raw.split(b'\n',1)
print('DIRECT_STDOUT_HEX',label,reference.stdout.hex(),'CWD',repr(cwd),'FIRST',repr(first),'TAIL',repr(tail),flush=True)
# 以系统文件身份而非手写盘符别名对照 cwd；其他每个输出字节仍须与不经外壳的 EXE 相同。
assert os.path.samefile(os.fsdecode(first),cwd),(first,cwd)
expected=[base64.b64encode(x.encode()) for x in args]
parts=tail.split(b'\n')
assert parts[:4]==expected and b'\n'.join(parts[5:])==data,(parts,expected)
# 不假定控制台编码，也不把字符替换算作已满足 UTF-8 输出。
utf8_resource=parts[4]=='资源成功'.encode()
barrier=threading.Barrier(4)
def concurrent_child(_):
    barrier.wait(timeout=30)
    return run(binary)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    outputs=list(pool.map(concurrent_child,range(4)))
paths=[]
for o in outputs:
    assert o.returncode==37 and o.stdout==reference.stdout,(o.returncode,o.stdout.hex(),reference.stdout.hex())
    stderr=o.stderr.decode('utf8').splitlines()
    assert len(stderr)==1 and stderr[0].strip(), stderr
    p=P(stderr[0]);assert p.is_absolute() and not p.exists(),p
    paths.append(os.path.normcase(os.path.normpath(p)))
assert len(set(paths))==4
print('WINDOWS_EXACT_DIRECT_CONTROL',label,sha,'4/4 identical stdout/exit, 4 unique deleted roots','UTF8_resource='+str(utf8_resource),'native=',hashlib.sha256(binary.read_bytes()).hexdigest(),flush=True)
