"""核验 Tomli 2.0.1 官方发行档、Git原件和原测试语料；不分发上游源码。"""
import base64,csv,hashlib,io,json,stat,subprocess,tarfile,urllib.request,zipfile
from email.parser import BytesParser
from pathlib import Path,PurePosixPath

VERSION="2.0.1"
COMMIT="36ef51d6a5a55e0eca077b58695390d041061bd4"
WHEEL="tomli-2.0.1-py3-none-any.whl"
SDIST="tomli-2.0.1.tar.gz"
ARCHIVES={
    WHEEL:("https://files.pythonhosted.org/packages/97/75/10a9ebee3fd790d20926a90a2547f0bf78f371b2f13aa822c759680ca7b9/"+WHEEL,
           "939de3e7a6161af0c887ef91b7d41a53e7c5a1ca976325f429cb46ea9bc30ecc"),
    SDIST:("https://files.pythonhosted.org/packages/c0/3f/d7af728f075fb08564c5949a9c95e44352e23dee646869fa104a3b2060a3/"+SDIST,
           "de526c12914f0c550d15924c62d72abc48d6fe7364aa87328337a31007fe8a4f"),
}
PINS={
    "LICENSE":"e859590f886cd78344206af1a8ccb3080d4385e0",
    "pyproject.toml":"adcf366c920682a6efe79e2dfda3e20bc5943ffa",
    "README.md":"2c856b4d47e19ee7b5ffc4680f275d8802c5e96b",
    "src/tomli/__init__.py":"4c6ec97ec6961bcf184b6e0b2437b9924db0b9de",
    "src/tomli/_parser.py":"f1bb0aa19a556725aa2ae2b8cea95489c99a9078",
    "src/tomli/_re.py":"994bb7493fd92865e6ab87c277ba5741b44c31a9",
    "src/tomli/_types.py":"d949412e03b29d70592c7721fe747e5085c2e280",
    "tests/test_data.py":"d73ff7cf49fe8111b3fc05aada13e64daf3649a4",
    "tests/burntsushi.py":"71228c65369572e751fc1b5cfce0b8098cf9e708",
    "tests/test_misc.py":"76fa5905fa49ef738fb6b9aba8d57c1f304bb946",
    "tests/__init__.py":"4e373619582774d8b2bd099defc9a71a33326d57",
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def blob(data):
    return hashlib.sha1(("blob "+str(len(data))+"\0").encode()+data).hexdigest()

def safe(name):
    p=PurePosixPath(name)
    assert name and not p.is_absolute() and "\\" not in name and ".." not in p.parts and p.parts
    return p

def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args])

def tree(root):
    assert git(root,"rev-parse","HEAD").decode().strip()==COMMIT
    assert not git(root,"status","--porcelain","--untracked-files=all")
    identity=git(root,"rev-parse","HEAD^{tree}").decode().strip()
    tracked={}
    for row in git(root,"ls-tree","-r","-z","HEAD","LICENSE","README.md","pyproject.toml","src/tomli","tests").split(b"\0"):
        if not row:continue
        meta,name=row.split(b"\t",1)
        mode,kind,expected=meta.decode().split()
        key=name.decode("utf-8")
        assert mode in ("100644","100755") and kind=="blob"
        path=root.joinpath(*safe(key).parts)
        assert path.is_file() and not path.is_symlink()
        data=path.read_bytes()
        assert blob(data)==expected,(key,blob(data),expected)
        tracked[key]={"blob":expected,"sha256":sha(data),"bytes":len(data)}
    for key,expected in PINS.items():
        assert tracked[key]["blob"]==expected,(key,tracked[key],expected)
    valid=[p for p in tracked if p.startswith("tests/data/valid/") and p.endswith(".toml")]
    invalid=[p for p in tracked if p.startswith("tests/data/invalid/") and p.endswith(".toml")]
    assert valid and invalid,("missing/empty original checked out corpus",len(valid),len(invalid))
    print("TOMLI_UPSTREAM_GIT",COMMIT,identity,"tracked",len(tracked),
          "original_valid",len(valid),"original_invalid",len(invalid),flush=True)
    return identity,tracked

def acquire(root,upstream,receipts):
    identity,tracked=tree(upstream)
    (receipts/"upstream-git-tree.json").write_text(json.dumps(
        dict(commit=COMMIT,tree=identity,files=tracked),sort_keys=True,indent=2))
    for name,(url,expected) in ARCHIVES.items():
        with urllib.request.urlopen(url,timeout=45) as response:
            assert response.geturl()==url
            data=response.read(2_000_000)
            assert response.read(1)==b""
        assert sha(data)==expected,(name,sha(data),expected)
        (root/name).write_bytes(data)
        print("TOMLI_OFFICIAL_ARCHIVE",name,len(data),expected,flush=True)
    # 发行源档中的每项真实原源码/测试/数据均与checkout比对；没有语料时只用该原commit。
    sdist={}
    with tarfile.open(root/SDIST,"r:gz") as a:
        seen=set()
        for member in a:
            path=safe(member.name)
            assert path.parts[0]=="tomli-"+VERSION and path not in seen
            seen.add(path)
            if member.isdir():continue
            assert member.isfile() and member.size<=2_000_000
            f=a.extractfile(member)
            assert f is not None
            data=f.read()
            key=PurePosixPath(*path.parts[1:]).as_posix()
            assert len(data)==member.size and key not in sdist
            sdist[key]=data
    for key in ("LICENSE","README.md","pyproject.toml"):
        assert blob(sdist[key])==PINS[key],(key,blob(sdist[key]))
    sdist_test={key for key in sdist if key.startswith("tests/")}
    for key in sdist_test:
        assert key in tracked and blob(sdist[key])==tracked[key]["blob"],key
    print("TOMLI_SDIST_TEST_SCOPE",len(sdist_test),"original_checkout_source",COMMIT,flush=True)
    with zipfile.ZipFile(root/WHEEL) as a:
        files={};seen=set()
        for inf in a.infolist():
            path=safe(inf.filename)
            assert path not in seen
            seen.add(path)
            mode=(inf.external_attr>>16)&0o170000
            assert mode in (0,stat.S_IFREG,stat.S_IFDIR)
            if inf.is_dir():continue
            assert inf.file_size<2_000_000
            data=a.read(inf);assert len(data)==inf.file_size
            files[inf.filename]=data
        record,=[n for n in files if n.endswith(".dist-info/RECORD")]
        rows=list(csv.reader(io.StringIO(files[record].decode())))
        assert len(rows)==len(files) and len({r[0] for r in rows})==len(rows)
        assert {r[0] for r in rows}==set(files)
        for name,digest,size in rows:
            data=files[name]
            if name==record:assert digest==size==""
            else:
                assert digest=="sha256="+base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
                assert int(size)==len(data)
        meta,=[p for p in files if p.endswith(".dist-info/METADATA")]
        msg=BytesParser().parsebytes(files[meta])
        assert msg["Name"]=="tomli" and msg["Version"]==VERSION and msg["Requires-Python"]==">=3.7"
        assert not msg.get_all("Requires-Dist",[])
        meta_wheel,=[p for p in files if p.endswith(".dist-info/WHEEL")]
        assert b"Root-Is-Purelib: true" in files[meta_wheel] and b"Tag: py3-none-any" in files[meta_wheel]
        license_name,=[p for p in files if PurePosixPath(p).name=="LICENSE"]
        assert blob(files[license_name])==PINS["LICENSE"]
        package={name:data for name,data in files.items() if name.startswith("tomli/")}
        expected={p.removeprefix("src/") for p in tracked if p.startswith("src/tomli/")}
        assert set(package)==expected,(set(package),expected)
        for name,data in package.items():
            git_path="src/"+name
            assert blob(data)==tracked[git_path]["blob"]
            possible=[p for p in (git_path,name) if p in sdist]
            assert len(possible)==1 and sdist[possible[0]]==data,(name,possible)
        print("TOMLI_WHEEL_RECORD",len(files),sha(files[record]),"pure",msg["Requires-Python"],flush=True)
    return package,tracked
