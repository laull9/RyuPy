# 独立合法EventPipe资格；不触及perf、不测速、不以类型/栈采样当精确分配总字节。
import json,os,pathlib,subprocess as sp,sys
P=pathlib.Path;here=P(__file__).resolve().parent;root=P(os.environ['RUNNER_TEMP'])/'stack-cal';root.mkdir()
env={k:v for k,v in os.environ.items() if not k.startswith(('DOTNET_EventPipe','DOTNET_EnableEventPipe','RYUPY_'))}
def cmd(args,cwd,opts=None):
    r=sp.run(args,cwd=cwd,env=opts or env,capture_output=True,timeout=300)
    assert r.returncode==0,(args,r.stdout[-1500:],r.stderr[-2000:])
    return r
def build(name,pkg):
    src=root/name;src.mkdir();(src/'Program.cs').write_bytes((here/(name+'.cs')).read_bytes())
    ref='<ItemGroup><PackageReference Include="Microsoft.Diagnostics.Tracing.TraceEvent" Version="[3.1.21]"/></ItemGroup>' if pkg else ''
    (src/(name+'.csproj')).write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings></PropertyGroup>'+ref+'</Project>')
    cmd(['dotnet','build','-c','Release','-o','bin-out'],src)
    if pkg:
        lib=json.loads((src/'obj/project.assets.json').read_bytes())['libraries']['Microsoft.Diagnostics.Tracing.TraceEvent/3.1.21'];assert lib['sha512'];print('TRACE_PARSER_SHA512',lib['sha512'],flush=True)
    return src/'bin-out'/name
parser=build('TraceReadStack',True);cal=build('StackCalibration',False)
for mode,t,marker,other in [('int','System.Int32[]','IntAllocSite','ShortAllocSite'),('short','System.Int16[]','ShortAllocSite','IntAllocSite')]:
    trace=root/(mode+'.nettrace')
    e=dict(env,DOTNET_EnableEventPipe='1',DOTNET_EventPipeConfig='Microsoft-Windows-DotNETRuntime:0x40000019:5',DOTNET_EventPipeEnableStackwalk='1',DOTNET_EventPipeOutputPath=str(trace),DOTNET_EventPipeCircularMB='128')
    proc=sp.Popen([cal,mode],cwd=root,env=e,stdout=sp.PIPE,stderr=sp.PIPE)
    out,err=proc.communicate(timeout=180)
    assert (proc.returncode,out,err)==(0,b'ok\n',b'') and trace.is_file()
    r=json.loads(cmd([parser,trace],root).stdout)
    print('STACK_CALIBRATION',mode,'pid',proc.pid,json.dumps(r,sort_keys=True),flush=True)
    assert r['rawLost']==0 and r['records']==r['rawCount'] and set(r['rawPids'])==set(r['pids'])=={proc.pid}
    assert r['records']>=300 and r['types'].get(t,0)/r['records']>=0.9 and r['unnamed']==0
    assert r['calibration'].get(t+'|'+marker,0)/r['types'][t]>=0.9 and r['calibration'].get(t+'|'+other,0)==0
