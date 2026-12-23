"""显式包星号：成员/命名 fromlist 与换代重试在两个 CP、JIT、删源搬迁 OneFile 上逐字比较。"""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile

FIXTURES = Path(__file__).resolve().parents[2]/"fixtures"

def run(argv,cwd,env=None):
    p=subprocess.run([str(x) for x in argv],cwd=cwd,env=env,timeout=600,capture_output=True)
    return p.returncode,p.stdout,p.stderr

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ("cli","cp39","cp312"):ap.add_argument(name,type=Path)
    ap.add_argument("--onefile",action="store_true")
    ap.add_argument("--chain",action="store_true")
    ap.add_argument("--graph",action="store_true")
    ap.add_argument("--dag",action="store_true")
    ap.add_argument("--mixed",action="store_true")
    ap.add_argument("--module-values",action="store_true",help="普通 import 的真实根/父公开值/缓存与多项顺序绑定")
    ap.add_argument("--package-fromlist",action="store_true",help="真实解析包的绝对/相对命名两阶段语义")
    ap.add_argument("--registry-tree",action="store_true",help="实际登记的完整包祖先路径")
    ap.add_argument("--values",action="store_true",help="真实模块值只读一次，逐目标按序发布")
    ap.add_argument("--parents",action="store_true",help="活跃祖先的命名凭据与已编译直接子源混合 fromlist")
    ap.add_argument("--self-fromlist",action="store_true",help="阶段一真实子发现，阶段二从同来源依次取值并绑定")
    ap.add_argument("--publications",action="store_true",help="显式跨星号逐键发布现场")
    ap.add_argument("--registry",action="store_true",help="真实包索引与非包预发布别名")
    ap.add_argument("--lineage",action="store_true",help="普通祖先执行与限定子树职责分离")
    ap.add_argument("--interfaces",action="store_true",help="原生字典逐键命名请求独立门控")
    ap.add_argument("--qualified",action="store_true")
    ap.add_argument("--qualified-relative-onefile",action="store_true",help="三图检查绝对/相对 JIT，另只重新发布一份以裸文件名构建的 OneFile。")
    args=ap.parse_args()
    if args.qualified_relative_onefile and (not args.qualified or args.onefile):
        ap.error("--qualified-relative-onefile 需要 --qualified 且与 --onefile 分开")
    cli=args.cli.resolve(); refs=[p.resolve() for p in (args.cp39,args.cp312)]
    cases=(("native_star_two_edges","pulley.zinc,pulley.amber"),("native_star_two_retry","lot.pre,lot.post")) if args.chain else (("native_star_membership","uno.exports"),("native_star_package_retry","neb.table"))
    if args.graph:cases=(("native_star_site_graph","pulley"),("native_star_site_retry","lot"))
    if args.dag:cases=(("native_star_dag_reexport","landing"),("native_star_dag_diamond","panel"),("native_star_dag_retry","bay"))
    if args.mixed:cases=(("native_star_mixed_aliases","amber"),("native_star_mixed_diamond","planet"),("native_star_mixed_retry","bay"))
    if args.qualified:cases=(("native_star_qualified_functions","umber"),("native_star_qualified_nested_parent","harbor"),("native_star_qualified_retry","orchard"))
    if args.interfaces:
        import runpy
        runpy.run_path(str(Path(__file__).with_name("registry_origin_controls.py")))["controls"](cli,refs,FIXTURES,run)
        cases=(("native_star_interface_late","parcel"),("native_star_interface_cache","cabinet"),("native_star_interface_cold","works"))
    if args.lineage:
        import runpy
        runpy.run_path(str(Path(__file__).with_name("lineage_controls.py")))["controls"](cli,refs,FIXTURES,run)
        cases=(("native_star_lineage_hooks","workshop.deck"),("native_star_lineage_chain","harbor.basin.market"),("native_star_lineage_retry","canal.deck"))
    if args.registry:
        import runpy
        runpy.run_path(str(Path(__file__).with_name("registry_package_controls.py")))["controls"](cli,refs,FIXTURES,run)
        cases=(("native_star_registry_package","atlas"),("native_star_registry_alias","relay"))
    if args.publications:
        import runpy
        runpy.run_path(str(Path(__file__).with_name("star_key_controls.py")))["controls"](cli,refs,FIXTURES,run)
        cases=(("native_star_live_writes","loom"),("native_star_live_retry","fjord"))
    if args.self_fromlist:
        import runpy
        runpy.run_path(str(Path(__file__).with_name("self_fromlist_controls.py")))["controls"](cli,refs,FIXTURES,run)
        cases=(("native_star_self_children","shipyard"),("native_star_self_failure","tavern"),("native_star_self_overlap","bazaar"))
    if args.parents:
        import runpy
        runpy.run_path(str(Path(__file__).with_name("active_parent_controls.py")))["controls"](cli,refs,FIXTURES,run)
        cases=(("native_star_parent_children","plaza"),("native_star_parent_retry","pier"))
    if args.values:
        import runpy
        runpy.run_path(str(Path(__file__).with_name("value_flow_controls.py")))["controls"](cli,refs,FIXTURES,run)
        cases=(("native_origin_value_chain","larch"),("native_origin_value_retry","elm"))
    if args.registry_tree:
        import runpy
        runpy.run_path(str(Path(__file__).with_name("registry_tree_controls.py")))["controls"](cli,refs,FIXTURES,run)
        cases=(("native_registry_lineage_tree","boreal"),("native_registry_lineage_retry","estuary"))
    if args.package_fromlist:
        import runpy
        runpy.run_path(str(Path(__file__).with_name("resolved_package_controls.py")))["controls"](cli,refs,FIXTURES,run)
        cases=(("native_resolved_fromlist_graph","oriole"),("native_resolved_fromlist_retry","tundra"))
    if args.module_values:
        import runpy
        runpy.run_path(str(Path(__file__).with_name("module_object_controls.py")))["controls"](cli,refs,FIXTURES,run)
        cases=(("native_module_object_graph","saffron"),("native_module_object_retry","berth"))
    for name,endpoint in cases:
        with tempfile.TemporaryDirectory(prefix="ryupy-package-star-") as tmp:
            root=Path(tmp); source=root/"src"
            shutil.copytree(FIXTURES/name,source,ignore=shutil.ignore_patterns("__pycache__"))
            entry=source/"entry.py"
            a,b=[run([cp,"-BS",entry],root) for cp in refs]
            assert a==b and a[0]==0 and a[1] and not a[2],(a,b)
            default=run([cli,"--native","run",entry],root)
            if args.module_values:
                if endpoint=="berth":assert default==a,default
                else:assert default==(0,a[1].replace(b"True True False None",b"True False True <module 'saffron.branch'>"),b"") and default!=a,default
                old=run([cli,"--native","--experimental-origin-package-fromlist",endpoint,"run",entry],root)
                assert old[0]!=0 and not old[1] and ("先行发布" if endpoint=="saffron" else "源初始化器效果未证明").encode() in old[2],old
            elif args.package_fromlist:
                if endpoint=="oriole":assert default==a,default
                else:assert default==(0,a[1].removesuffix(b"False True\n")+b"True True\n",b"") and a!=default,(default,a)
                old=run([cli,"--native","--experimental-origin-registry-tree",endpoint,"run",entry],root)
                assert old[0]!=0 and not old[1] and ("普通回边："+endpoint).encode() in old[2],old
            elif args.registry_tree:
                if endpoint=="estuary":assert default==a,default
                else:assert default[0]!=0 and default[1]==b"True True True\n xml xml.etree\n" and b"module 'xml' has no attribute '__path__'" in default[2],default
                old=run([cli,"--native","--experimental-origin-values",endpoint,"run",entry],root)
                assert old[0]!=0 and not old[1] and "根外源：xml.etree.ElementTree".encode() in old[2],old
            elif args.values:
                old=run([cli,"--native","--experimental-origin-parents",endpoint,"run",entry],root)
                assert old[0]!=0 and not old[1] and ("先行命名发布".encode() if endpoint=="larch" else "初始化器效果未证明".encode()) in old[2],old
                assert default==a,default  # 两个旧默认都正确；显式资格提升不是默认兼容性成绩。
            elif args.parents:
                if name=="native_star_parent_children":assert default==a,default
                else:assert default==(0,a[1].replace(b"(5, 23, None) True False",b"(5, 23, None) True True"),b""),default
                old=run([cli,"--native","--experimental-qualified-origins",endpoint,"run",entry],root)
                assert old[0]!=0 and not old[1] and "活跃祖先尚无明确".encode() in old[2],old
            elif args.self_fromlist:
                if name=="native_star_self_children":assert default==a,default
                elif name=="native_star_self_failure":
                    assert default==(0,a[1].replace(b"True False True",b"True True True"),b""),default
                else:assert default[0]!=0 and not default[1] and b"KeyError: 'bazaar.second'" in default[2],default
            elif args.publications:
                if name=="native_star_live_retry":assert default==a,default
                else:assert default[0]!=0 and not default[1] and b"E0100" in default[2],default
            elif args.registry:
                if name=="native_star_registry_package":
                    assert default[0]!=0 and b"__path__" in default[2] and default[1]!=a[1],default
                else:
                    assert default[0]!=0 and not default[1] and b"No module named 'posixpath'" in default[2],default
                old=run([cli,"--native","--experimental-origin-native-names",endpoint,"run",entry],root)
                assert old[0]!=0 and not old[1] and "根外源".encode() in old[2],old
            elif args.lineage:
                if name=="native_star_lineage_retry":
                    assert default==a,default
                else:
                    assert default[0]!=0 and default[1]==a[1].splitlines(keepends=True)[0] and b"__all__ shape changed" in default[2],default
                old=run([cli,"--native","--experimental-origin-native-names",endpoint,"run",entry],root)
                assert old[0]!=0 and not old[1],old
            elif args.interfaces:
                if name=="native_star_interface_late":
                    assert default[0]!=0 and not default[1] and b"__all__ shape changed" in default[2],default
                else:
                    assert default==a,default
                old=run([cli,"--native","--experimental-qualified-origins",endpoint,"run",entry],root)
                assert old[0]!=0 and not old[1] and "根外源".encode() in old[2],old
            elif args.qualified and name=="native_star_qualified_retry":
                assert default[0]!=0 and default[1]==b"AttributeError\nFalse False shelf 12\n" and b"__dict__" in default[2],default
            else:
                assert default[0]!=0 and not default[1] and b"E0100" in default[2],default
            if args.qualified:
                rejected=run([cli,"--native","--experimental-package-star-mixed",endpoint,"run",entry],root)
                assert rejected[0]!=0 and not rejected[1],rejected
            if args.mixed:
                rejected=run([cli,"--native","--experimental-package-star-dag",endpoint,"run",entry],root)
                assert rejected[0]!=0 and not rejected[1] and "未证明".encode() in rejected[2],rejected
            if args.dag:
                old=run([cli,"--native","--experimental-package-star-graph",endpoint,"run",entry],root)
                assert old[0]!=0 and not old[1] and "封闭".encode() in old[2],old
            if args.graph:
                pair="pulley.zinc,pulley.amber" if endpoint=="pulley" else "lot.pre,lot.marker"
                old=run([cli,"--native","--experimental-package-star-chain",pair,"run",entry],root)
                assert old[0]!=0 and not old[1] and "合同内".encode() in old[2],old
            if args.chain:
                one,two=endpoint.split(",")
                for flag,names in [("--experimental-package-star",one),("--experimental-package-star-chain",two+","+one),("--experimental-package-star-chain",one+","+one)]:
                    rejected=run([cli,"--native",flag,names,"run",entry],root)
                    assert rejected[0]!=0 and not rejected[1] and ("合同内".encode() in rejected[2] or "不同".encode() in rejected[2]),rejected
            pref=[cli,"--native","--experimental-origin-module-values" if args.module_values else "--experimental-origin-package-fromlist" if args.package_fromlist else "--experimental-origin-registry-tree" if args.registry_tree else "--experimental-origin-values" if args.values else "--experimental-origin-parents" if args.parents else "--experimental-origin-registry" if args.registry else "--experimental-origin-lineage" if args.lineage else "--experimental-origin-native-names" if args.interfaces else "--experimental-qualified-origins" if (args.qualified or args.publications or args.self_fromlist) else "--experimental-package-star-mixed" if args.mixed else "--experimental-package-star-dag" if args.dag else "--experimental-package-star-graph" if args.graph else "--experimental-package-star-chain" if args.chain else "--experimental-package-star",endpoint]
            check=run([*pref,"run",entry],root)
            assert check==a,(check,a)
            if args.qualified:
                for spelling in ("entry.py","./entry.py"):
                    relative=run([*pref,"run",spelling],source)
                    assert relative==a,(spelling,relative,a)
            print(name,"JIT",hashlib.sha256(a[1]).hexdigest(),flush=True)
            relative_aot=args.qualified_relative_onefile and name=="native_star_qualified_nested_parent"
            if not args.onefile and not relative_aot:continue
            out=root/"build"
            compiled=run([*pref,"build","entry.py" if relative_aot else entry,"--onefile","-o",out],source if relative_aot else root)
            assert compiled[0]==0,compiled
            assert list(out.rglob("*.ilc.rsp"))
            assert not any(p.is_file() and (p.suffix in {".py",".pyc"} or "libpython" in p.name.lower()) for p in (out/"entry.dist").rglob("*"))
            target=root/"迁移";target.mkdir()
            app=target/"app";shutil.move(out/"entry.onefile/entry",app)
            shutil.rmtree(source);shutil.rmtree(out)
            clean=root/"empty";clean.mkdir()
            env=dict(PATH="",HOME=str(clean),TMPDIR=str(clean),LC_ALL="C.UTF-8",DOTNET_ROOT="/missing",PYTHONHOME="/missing",PYTHONPATH="/missing",
                     LD_DEBUG="files",LD_DEBUG_OUTPUT=str(root/"loader"))
            result=run([app],clean,env)
            assert result==a,(result,a)
            logs=[f.read_bytes().lower() for f in root.glob("loader.*")]
            assert sum(b"transferring control:" in v for v in logs)>=2
            assert not any(k in v for v in logs for k in (b"libcoreclr",b"libpython",b"libhostfxr",b"ryupy.cpython"))
            assert not list(clean.iterdir())
            print(name,"OneFile",hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)

if __name__=="__main__":main()
