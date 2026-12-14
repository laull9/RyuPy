import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types

if not __debug__:
    raise SystemExit("requires asserts")
ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
TEMP = Path(os.environ['RUNNER_TEMP'])
WORK, OUT = TEMP/'body-work', TEMP/'results'
PIN = '0d4f1318def0d1957ccb9b645fe4b13328dd5eef'
PY = {'312':Path(sys.executable),'39':TEMP/'limit39/bin/python'}
ENTRIES = {
    'sortedcontainers':('80e97651fc30814964599269ca202a626b6ed9d923d79de1c0e930f96138491a',
                       'd2d4fb2e49d5416a3500ed16822ffe3fd7b14f1736ee9d60a6745dcf3be85f45'),
    'tabulate':('00977b83256c2f95d931ac1699dd4f40bce89ad74eab89123e30092b0af378d0',
                '95db25d24eea531e43aa75dcb084c7422afa0364d4e46ad15c45de813d45cf95'),
}
INPUTS={
 'sortedcontainers':'5ff5f92ee463bdeefb2b0b8942b0d44aed13f39e7d61ca28c106c09e3b8ced31',
 'sortedcontainers.sorteddict':'cdae4b9c43593063c89ff25912bd12d2d0d77c4b3126c7c49da9e1ea52e54d93',
 'sortedcontainers.sortedlist':'af003574cf1c7b4f5e6f60cc8cb39f1e88a4842c7f45f9399ee13f352b1faf72',
 'sortedcontainers.sortedset':'e51236094246326d62837f9d85b3abcc397c68fa8378f92824f428ab444e4bb3',
 'tabulate':'5f7af0a28fcd713b830c97388675945fa8c4950b05b58f8d187c900a5752d57d',
 'tabulate.version':'4155698e74e8afddf29be4dbe98fd7b4bffaa6643732da0dcb743a234a3762a8',
}
CLEAN=dict(PATH="",LC_ALL="C.UTF-8",NO_COLOR="1",COLUMNS="80",PYTHONHOME="/absent",PYTHONPATH="/absent")


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def once(s,a,b,n=1):
    assert s.count(a)==n, a
    return s.replace(a,b)


b=types.ModuleType("locked_publish")
buildfile=ROOT/"tools/recipe_confirm/builds.py"
raw=buildfile.read_bytes()
assert hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()=="0aaffc2b122849c862c78a66031b5ee1775cf1da"
exec(compile(once(raw.decode(),"10.0.404","10.0.403",2),str(buildfile),"exec"),b.__dict__)
g=b.s3



def run(cmd,env,cwd,inp=b""):
    r=subprocess.run(cmd,cwd=cwd,env=env,input=inp,capture_output=True,timeout=90)
    assert r.returncode==0 and not r.stderr,(str(cmd),r.returncode,r.stderr[-1300:])
    return r.stdout


def sources(root):
    return {p.relative_to(root).as_posix():sha(p) for p in root.rglob('*') if p.is_file()}


def repeated(text):
    # The third-party code is untouched. These are distinct additional applications, not original entry results.
    lines=text.splitlines()
    assert lines[1].startswith("from ") and lines[2]==""
    return lines[1]+'\ncount = int(input())\nfor iteration in range(count):\n'+''.join(
        ('    '+line if line else '')+'\n' for line in lines[3:])



MD={"__main__":"8a79c507146ac0f04dc46d7384a92d2638b86e744ab55c9861ddf4203d774dcc","markdown":"75fcf0c1da46f4bf102c43c1a4b14f207c7f04dd39e9a657a7dc5989f4f16085","markdown.__meta__":"2be62be9c89e31058c62df5fed1c7c3c6917d8f62acf869525dba965ffc21364","markdown.blockparser":"8f80902265698aaee0f69cfcc02c6fcd3eb55ff4f68920235eea47264f0fdde0","markdown.blockprocessors":"759168397001b8eb390053695abaec54498f7b58bcfc955ee2b3aeb1d4513c00","markdown.core":"0f2cb30ec99df8a72e129f1959428901e502b7b07b1b727735ea99aa9dcba612","markdown.extensions":"f73d6486c74a095ae6ac9ff619fc6d3c07630f717231ee6f842ef098ce0ef66d","markdown.htmlparser":"744afa204ee2f5be9373581d08b646796c3a83af84fa32b567828f8fcc8693c4","markdown.inlinepatterns":"eff1c5e674cec906a0fc2c81814e30c26b88e9a323b5a76f19a7724bd20fdb5c","markdown.postprocessors":"7988ba796d261ae7665a99ac5b8e6176e2f05fae99afc05fe385b253dbcaa7e2","markdown.preprocessors":"a6ae4d9c72a4392550788a3e6a30be62de3892fc8c57dec3d381413905dcb493","markdown.serializers":"62d005610a0e769fd3026606a30ea7068d1e07a23e4a5e0f4cb74b0df4091f04","markdown.treeprocessors":"a38767a1966c21e555f2a478e4d8ebf178302a57966034b9a6ff1d290849beff","markdown.util":"bc9d44d318cccc30254ea2d44895a0744bf17507cb5c311852cb0e40cc3d90f4","_markupbase":"cb14dd6f2e2439eb70b806cd49d19911363d424c2b6b9f4b73c9c08022d47030","html":"923d82d821e75e8d235392c10c145ab8587927b3faf9c952bbd48081eebd8522","html.entities":"d9c65fb2828dbc1f3e399058a341d51e9375ec5bca95a8e92599c41bd5b78bde","html.parser":"952f1d7dd5be98b6f78801c6904a38e3e2beceb4783efb76c5e22948f0a58092"}
DOC='fe90f345b27483943d3bde91e65f9cad778c242df31a985dcc3b33a828100c02'
HTML='54f20a68ed9af3645bd1bda68a0aae5961b1b3eb57b457b468794f013e372b93'
MDR='''import sys
from markdown import markdown
count = int(sys.argv[1])
text = sys.stdin.read().lstrip("\\ufeff")
for iteration in range(count):
    print(markdown(text, output_format="html"), end="")
'''
SIZES={"sortedcontainers":16384,"tabulate":4096,"markdown":4}
FILE="輸 出.html"
def build():
    assert g.run.revision("HEAD")==PIN and g.run.REPO==ROOT
    assert not any(k.startswith("RYUPY_") for k in os.environ)
    assert all(run([p,"-IBS","-c","import sys;print(sys.implementation.name,sys.version.split()[0])"],
                   os.environ,WORK)==("cpython "+("3.12.13" if k=="312" else "3.9.25")+"\n").encode() for k,p in PY.items())
    initial=sources(WORK/"stock")
    rt={}
    for profile in ("out","codec"):
        path=WORK/profile
        extra=["-p:RyuPyNativeCodecFile=true"] if profile=="codec" else []
        subprocess.run(["dotnet","build",WORK/"stock/runtime/RyuPy.Runtime/RyuPy.Runtime.csproj","-c","Release","-m:1",
                        "--artifacts-path",path,*extra],check=True)
        rt[profile]=path/"bin/RyuPy.Runtime/release"/g.DLL
        assert sources(WORK/"stock")==initial and rt[profile].is_file()
    assert sha(rt["out"])!=sha(rt["codec"])
    g.save(OUT/"identity.json",dict(base=PIN,trigger=os.environ["GITHUB_SHA"],cli=sha(g.CLI),
         runtime={a:sha(p) for a,p in rt.items()},oracle={a:sha(p) for a,p in PY.items()},
         binder=False,optional=False,coordinates=False,sizes=SIZES))
    return rt


# From AOT directory receipts only: ZIP 16734177789 (4 inputs), 16722577034 (CLI HTML).
HIST={"sortedcontainers-original":"e99b7c34e21139f209ab82e315df59e0569e7a882c59cde0c7663ece64bafe31","sortedcontainers-repeat":"a670e0ad88dc41757d56efca2e6a64e327d4f7220e7cff07f499a7feb6e843c7","tabulate-original":"55c3f0f3f96b26ca18a39381e8f51e1553dcc7b4116602438a9241a08c788a22","tabulate-repeat":"a71dce6ec9d3279d875cfad482b542a19ded4575d0059ec0c580c9f44ebd48ad","markdown-original":"d977a90a489a1f5e95b0ccade425407137e34c913cabe6659fd2e8618ff2bff9"}
def provenance(tag,src,proof,pe,dd,dll,smap):
    # No mode equality: JIT and NativeAOT have distinct code generation contracts.
    j=proof/"jit"
    j.mkdir()
    for item in (pe,pe.parent/g.DLL,pe.with_suffix(".source-plan.json"),pe.parent/"module-environment.json"):
        shutil.copyfile(item,j/item.name)
        assert sha(item)==sha(j/item.name)
    assert sha(j/g.DLL)==sha(dll)
    modules=g.read(j/"module-environment.json")["modules"]
    assert len(modules)==len(smap) and set(smap)=={r['module'] for r in modules} and all(r['compiled'] for r in modules)
    aot=dd/pe.name
    rec=g.read(dd/"receipt.json")
    assert sha(aot)==rec["inputs"][pe.name] and sha(dll)==rec["inputs"][g.DLL]
    image=bytearray(aot.read_bytes())
    assert len(image)>64 and image[:2]==b'MZ'
    at=int.from_bytes(image[60:64],'little')
    assert image[at:at+4]==b'PE\0\0' and at+12<=len(image)
    stamp=image[at+8:at+12].hex()
    image[at+8:at+12]=bytes(4)
    normalized=hashlib.sha256(image).hexdigest()
    def identity(p):return dict(sha=sha(p),length=p.stat().st_size)
    g.save(proof/"pe.json",dict(source_root=str(src),jit=identity(pe),aot=identity(aot),
           aot_timestamp=stamp,aot_normalized=normalized,historical_aot=HIST.get(tag),
           runtime=sha(dll),exe=rec["exe"],sources=smap))
    if tag!="markdown-repeat":
        assert HIST[tag]==normalized,(tag,HIST[tag],normalized)

def make(name,repeat,roots,rt):
    md=name=="markdown"
    tag=name+("-repeat" if repeat else "-original")
    print("stage",tag,flush=True)
    dest=WORK/tag
    dest.mkdir()
    proof=OUT/tag
    proof.mkdir()
    # Preserve the historical absolute compile-time __file__ in original Markdown.
    src=WORK/"md-src" if md and not repeat else dest/"source"
    src.mkdir()
    if md:
        inc=src
        _,doc=b.md.md_source(src)
        assert hashlib.sha256(doc).hexdigest()==DOC
        entry=src/"markdown_driver.py" if repeat else src/"markdown/__main__.py"
        if repeat:entry.write_text(MDR)
        else:assert sha(entry)==MD["__main__"]
        smap=MD|{"__main__":sha(entry)}
        outsha=HTML
    else:
        inc=src/roots[name].name
        shutil.copytree(roots[name],inc)
        sample=ROOT/"tests/projects/entries"/(name+"_sample.py")
        original,outsha=ENTRIES[name]
        assert sha(sample)==original
        entry=src/(name+"_driver.py" if repeat else sample.name)
        if repeat:entry.write_text(repeated(sample.read_text()))
        else:shutil.copyfile(sample,entry)
        smap={"__main__":sha(entry),**{k:v for k,v in INPUTS.items() if k.split('.')[0]==name}}
    shutil.copyfile(entry,proof/entry.name)
    snap=sources(src)
    oracle=dest/"oracle"
    shutil.copytree(src,oracle)
    where=oracle/entry.relative_to(src)
    cenv=dict(PATH="",LC_ALL="C.UTF-8",COLUMNS="80",NO_COLOR="1",PYTHONHASHSEED="0",
              PYTHONPATH=str(oracle/inc.relative_to(src)))
    ccmd=["-BS",str(where)]
    data=doc if md else b""
    n=SIZES[name]
    counts=[1,n,n*2,n*3] if repeat else [1]
    expected={}
    outname=FILE if md and not repeat else None
    for count in counts:
        args=(([str(count)] if repeat else ["-e","utf-8","-o","html","--file="+FILE]) if md else [])
        inp=data if md or not repeat else (str(count)+"\n").encode()
        def check(cmd,env):
            with tempfile.TemporaryDirectory(dir=dest) as d:
                got=run([*cmd,*args],env,d,inp)
                if outname:
                    assert got==b""
                    got=(Path(d)/outname).read_bytes()
                assert os.listdir(d)==([outname] if outname else [])
                return got
        for key,py in PY.items():
            output=check([py,*ccmd],cenv)
            if not repeat:
                assert hashlib.sha256(output).hexdigest()==outsha
                (proof/(key+".output")).write_bytes(output)
            else:
                assert output==(OUT/(name+"-original")/(key+".output")).read_bytes()*count
            row=dict(hash=hashlib.sha256(output).hexdigest(),length=len(output),argv=args,
                     input_sha=hashlib.sha256(inp).hexdigest(),file=outname)
            assert expected.setdefault(count,row)==row
        (dest/f"stdin-{count}").write_bytes(inp)
    g.save(proof/"oracle.json",dict(rows=expected,sources=smap,original=not repeat))
    dll=rt["codec" if md else "out"]
    # Validate the changed application before publishing, including fresh repeated renders.
    jit=dest/"managed"
    b.md.build(entry,jit,dll.parent,os.environ,dest,inc)
    pe=jit/"internal"/(entry.stem+".dll")
    assert sha(pe.parent/g.DLL)==sha(dll)
    for count in ([1,n] if repeat else [1]):
        inp=(dest/f"stdin-{count}").read_bytes()
        args=expected[count]["argv"]
        got=check([jit/entry.stem],dict(CLEAN,DOTNET_ROOT=os.environ["DOTNET_ROOT"]))
        assert hashlib.sha256(got).hexdigest()==expected[count]["hash"]
    moved=dest/"獨 立"
    dd=proof/"standalone"
    b.publish(entry,["-I",str(inc)],"A","standalone",dll,smap,moved,dd)
    native=moved/entry.stem
    provenance(tag,src,proof,pe,dd,dll,smap)
    assert snap==sources(src) and snap==sources(oracle)
    shutil.rmtree(src);shutil.rmtree(jit)
    assert not src.exists()
    frozen=sources(moved)
    assert frozen==g.read(dd/"receipt.json")["dist"]
    for count in counts:
        inp=(dest/f"stdin-{count}").read_bytes()
        args=expected[count]["argv"]
        got=check([native],CLEAN)
        assert hashlib.sha256(got).hexdigest()==expected[count]["hash"]
        if count==1:
            prefix=proof/"loader"
            assert check([native],dict(CLEAN,LD_DEBUG="libs,files",LD_DEBUG_OUTPUT=str(prefix)))==got
            log,=proof.glob("loader.*")
            raw=log.read_bytes()
            assert b"transferring control:" in raw and os.fsencode(native) in raw
            assert not any(x in raw.lower() for x in (b"libpython",b"libcoreclr",b"libhostfxr"))
    assert frozen==sources(moved)
    return dict(tag=tag,cmd={"C":[str(PY["312"]),*ccmd],"R":[str(native)]},
                env={"C":cenv,"R":CLEAN},expected=expected,dest=str(dest),
                frozen=frozen,oracle=snap,entry_hash=sha(where))

def main():
    import urllib.request
    b.md.REPO=WORK/"md-input"
    row,=[s.split("\t") for s in (ROOT/"tests/projects/lock.tsv").read_text().splitlines() if s.startswith("markdown\t")]
    assert row[1:3]==["3.5.2","Markdown-3.5.2.tar.gz"] and row[4].startswith("https://files.pythonhosted.org/")
    archive=b.md.REPO/"third_party/projects/_dist"/row[2]
    archive.parent.mkdir(parents=True)
    with urllib.request.urlopen(row[4],timeout=30) as response,archive.open("xb") as dest:
        shutil.copyfileobj(response,dest)
    assert sha(archive)==row[3]
    rt=build()
    _,args=g.run.inputs(WORK)
    assert args[::2]==["-I"]*3
    roots={name:Path(p) for (name,_,_),p in zip(g.run.ARCHIVES,args[1::2],strict=True)}
    units={}
    for name in SIZES:
        units[name]=[make(name,r,roots,rt) for r in (False,True)]
    shutil.rmtree(WORK/"app")
    g.save(OUT/"units.json",dict(units=units,sizes=SIZES))
    result=subprocess.run([sys.executable,"-IBS",HERE/"charge.py",OUT])
    ident=g.read(OUT/"identity.json")
    assert sha(g.CLI)==ident["cli"] and all(sha(dll)==ident["runtime"][profile] for profile,dll in rt.items())
    result.check_returncode()

if __name__=="__main__":
    main()
