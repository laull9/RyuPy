"""审计真正应用 PE 的方法体，而不是字符串表或没有联到应用的 Runtime。"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

def run(cmd,cwd):
    p=subprocess.run(list(map(str,cmd)),cwd=cwd,timeout=180,capture_output=True)
    assert p.returncode==0,(p.stdout,p.stderr)
    return p.stdout.decode().splitlines()
def main():
    cli=Path(sys.argv[1]).resolve()
    here=Path(__file__).resolve().parent; fixture=here.parents[1]/'fixtures'
    with tempfile.TemporaryDirectory(prefix="native-value-pe-") as t:
        root=Path(t); audit=root/'audit';audit.mkdir()
        (audit/'audit.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><Nullable>enable</Nullable></PropertyGroup></Project>')
        shutil.copy(here/'value_calls.cs',audit/'Program.cs')
        run(['dotnet','build','-p:NuGetAudit=false','--nologo'],audit)
        if "--module-values" in sys.argv:
            for case,owner,recipes in (("graph","saffron",[
                ["O%branch~original","Ishadow~branch","I*"],
                ["O%saffron~owner","O^saffron~saffron","O%branch~shadowed","O%leaf~leaf","Ioriginal~original"]]),
                ("retry","berth",[["O%ferry~first","O%pier~last","I*"],["O%berth~original"]])):
                src=root/case;shutil.copytree(fixture/("native_module_object_"+case),src,ignore=shutil.ignore_patterns("__pycache__"))
                dst=root/(case+"-out");run([cli,"--native","--experimental-origin-module-values",owner,"build",src/"entry.py","-o",dst],root)
                lines=run(["dotnet",audit/"bin/Debug/net10.0/audit.dll","--sites",dst/"internal/entry.dll"],root)
                rows=[line.split()[1:] for line in lines]
                assert sum(row.count("BindQualifiedModuleObjects") for row in rows)==1 and not any("BindQualifiedPackageFromList" in row for row in rows),lines
                decoded=[[v.replace("ImportQualifiedModuleObject:","O").replace("ImportQualifiedSite:","I") for v in row] for row in rows]
                assert all(r in decoded for r in recipes),(recipes,lines)
                print("REAL_PE_MODULE_OBJECT",case,recipes,flush=True)
            return
        if "--package-fromlist" in sys.argv:
            for case,owner,expected in (
                ("graph","oriole",["nothing~shadow","shadow~alias+mint~fresh","*","voucher~card+issue~evidence","issue~again+voucher~other"]),
                ("retry","tundra",["nothing~blank","ice~first+bridge~second","*"])):
                src=root/case;shutil.copytree(fixture/("native_resolved_fromlist_"+case),src,ignore=shutil.ignore_patterns("__pycache__"))
                dst=root/(case+"-out")
                run([cli,"--native","--experimental-origin-package-fromlist",owner,"build",src/"entry.py","-o",dst],root)
                lines=run(["dotnet",audit/"bin/Debug/net10.0/audit.dll","--sites",dst/"internal/entry.dll"],root)
                rows=[line.split()[1:] for line in lines]
                assert sum(row.count("BindQualifiedPackageFromList") for row in rows)==1 and not any("BindQualifiedRegistryTree" in row for row in rows),lines
                assert ["ImportQualifiedSite:"+r for r in expected] in rows,lines
                print("REAL_PE_RESOLVED_PACKAGE",case,expected,flush=True)
            return
        for case,owner,expected in (
            ('chain','larch',['I','=source~first+source~second','=empty~blank','I','=source~last+source~first','I']),
            ('retry','elm',['I','=keep~saved+keep~spare','=void~zero','I','I','=ready~last+ready~later'])):
            src=root/case;shutil.copytree(fixture/('native_origin_value_'+case),src,ignore=shutil.ignore_patterns('__pycache__'))
            dst=root/(case+'-out')
            run([cli,'--native','--experimental-origin-values',owner,'build',src/'entry.py','-o',dst],root)
            lines=run(['dotnet',audit/'bin/Debug/net10.0/audit.dll',dst/'internal/entry.dll'],root)
            rows=[line.split()[1:] for line in lines]
            assert sum(row.count('BindQualifiedValueFlow') for row in rows)==1 and not any('BindQualifiedParentSearch' in row for row in rows),lines
            calls=[[v.split(':',1)[1] if v.startswith('PublishQualifiedValueSite:') else 'I' if v=='ImportQualifiedSite' else v for v in row] for row in rows]
            assert sum(any(v.startswith('=') for v in row) for row in calls)==1 and expected in calls,lines
            print('REAL_PE_DIRECT_VALUE_RHS',case,expected,flush=True)
if __name__=='__main__':main()
