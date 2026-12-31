"""冻结上游 html2text 发布档及原测试；仅临时目录，不改包、不分发源码或二进制。"""
import base64,csv,hashlib,io,json,os,stat,tarfile,urllib.request,zipfile
from email.parser import BytesParser
from pathlib import Path,PurePosixPath

VERSION="2025.4.15"
COMMIT="92c191e6abac90957cffabcec316915032d22d9f"
WHEEL="html2text-2025.4.15-py3-none-any.whl"
SDIST="html2text-2025.4.15.tar.gz"
ARCHIVES={
    WHEEL:("https://files.pythonhosted.org/packages/1d/84/1a0f9555fd5f2b1c924ff932d99b40a0f8a6b12f6dd625e2a47f415b00ea/"+WHEEL,
           "00569167ffdab3d7767a4cdf589b7f57e777a5ed28d12907d8c58769ec734acc"),
    SDIST:("https://files.pythonhosted.org/packages/f8/27/e158d86ba1e82967cc2f790b0cb02030d4a8bef58e0c79a8590e9678107f/"+SDIST,
           "948a645f8f0bc3abe7fd587019a2197a12436cd73d0d4908af95bfc8da337588"),
}
PINS={
    "COPYING":"94a9ed024d3859793618152ea559a168bbcbb5e2",
    "pyproject.toml":"6e6aa6c5b773fbcc5937c2fee52bff71be7e4803",
    "README.md":"15ff7a49fa38a31a3396740430eaa54ca530a464",
    "MANIFEST.in":"28e2838753093dc77739467c9b67d57390978119",
    "tox.ini":"ceadeccc200b7d1f37bfffeed6da87a3559a8485",
    "html2text/__init__.py":"621fa7441af08040ffd19c3941e70589da5237ca",
    "html2text/__main__.py":"4e28416e104515e90fca4b69cc60d0c61fd15d61",
    "html2text/cli.py":"e19a099b53f33d6b575cd97025ea853323909e45",
    "html2text/config.py":"ee316b4e07506286065b956a691f9e72c7778c9a",
    "html2text/_typing.py":"eed83251cd381e68c0c5062ac3a50b97fbc3a483",
    "html2text/elements.py":"2533ec084e664f6c4cd19adb175325de0c844d55",
    "html2text/utils.py":"8f77668374709922c52cc4f112957a888c9cdfa3",
    "test/test_html2text.py":"1f16b4fc3f8d2ed49fed574797b96115c4e40b73",
    "test/sup_tag.html":"d2424fd573f0a6d9da3629b2e987dd1df3adf50b",
    "test/sup_tag.md":"cf1910c7508c7ed108800df505893b4484e4d9d3",
    "test/sub_tag.html":"5914bf0723a5ad5a158126f09440d2cfd09c1c63",
    "test/sub_tag.md":"5502ac24616a947287dc66efac50639e280ac4b4",
    "test/default_image_alt.html":"b1f04defe751627bf2cb3e7806fa7857f6f23b95",
    "test/default_image_alt.md":"a4d9cc244dcf84ab8ce737887ac5732fb82410fc",
    "test/wrap_tables.html":"d7788007c4bcde3d1856e68b85173047d970e237",
    "test/wrap_tables.md":"39fbdec58d09bdb29766489f422ca7c0fadae585",
    "test/table_ignore.html":"d2966aaed11a536ec0d89795b71f25c8cf71e3ba",
    "test/table_ignore.md":"f2d372ebc22f105762a6886784c463e13c279f7b",
}
CASES={
    "sup_tag":["--include-sup-sub"],
    "sub_tag":["--include-sup-sub"],
    "default_image_alt":["--default-image-alt=Image"],
    "wrap_tables":["--wrap-tables"],
    "table_ignore":["--ignore-tables"],
}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def blob(data):
    return hashlib.sha1(("blob "+str(len(data))+"\0").encode()+data).hexdigest()

def safe(name):
    p=PurePosixPath(name)
    assert name and not p.is_absolute() and "\\" not in name and ".." not in p.parts and p.parts,(name,p)
    return p

def acquire(root):
    for name,(url,expected) in ARCHIVES.items():
        with urllib.request.urlopen(url,timeout=45) as response:
            assert response.geturl()==url
            data=response.read(2_000_000)
            assert response.read(1)==b""
        assert digest(data)==expected,(name,digest(data),expected)
        (root/name).write_bytes(data)
        print("UPSTREAM_ARCHIVE_PIN",COMMIT,name,len(data),expected,flush=True)
    src=root/"sdist";src.mkdir()
    with tarfile.open(root/SDIST,"r:gz") as archive:
        seen=set()
        for member in archive:
            p=safe(member.name)
            assert p.parts[0]=="html2text-"+VERSION,(member.name,p)
            assert p not in seen
            seen.add(p)
            target=src.joinpath(*p.parts[1:])
            if member.isdir():
                target.mkdir(parents=True,exist_ok=True)
                continue
            assert member.isfile() and member.size<=2_000_000,(member.name,member.type)
            f=archive.extractfile(member)
            assert f is not None
            data=f.read();assert len(data)==member.size
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
    for name,expected in PINS.items():
        data=(src/name).read_bytes()
        assert blob(data)==expected,(name,blob(data),expected)
        print("UPSTREAM_SOURCE_BLOB",name,expected,len(data),digest(data),flush=True)
    wheel=root/"wheel";wheel.mkdir()
    with zipfile.ZipFile(root/WHEEL) as archive:
        files={}
        all_paths=set()
        for inf in archive.infolist():
            p=safe(inf.filename)
            assert p not in all_paths,(inf.filename,p)
            all_paths.add(p)
            mode=(inf.external_attr>>16)&0o170000
            assert mode in (0,stat.S_IFDIR,stat.S_IFREG),(inf.filename,mode)
            if inf.is_dir():
                continue
            assert inf.file_size<2_000_000
            data=archive.read(inf);assert len(data)==inf.file_size
            files[inf.filename]=data
        record,=[n for n in files if n.endswith(".dist-info/RECORD")]
        rows=list(csv.reader(io.StringIO(files[record].decode("utf-8"))))
        assert len(rows)==len(files)
        assert len({row[0] for row in rows})==len(rows)
        assert {row[0] for row in rows}==set(files)
        for name,hash_value,size in rows:
            data=files[name]
            if name==record:
                assert hash_value==size==""
            else:
                assert hash_value=="sha256="+base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
                assert int(size)==len(data)
        metadata,=[n for n in files if n.endswith(".dist-info/METADATA")]
        msg=BytesParser().parsebytes(files[metadata])
        assert msg["Name"]=="html2text" and msg["Version"]==VERSION
        assert msg["Requires-Python"]==">=3.9"
        assert not msg.get_all("Requires-Dist",[])
        assert msg["License-Expression"]=="GPL-3.0-or-later"
        whl_meta,=[n for n in files if n.endswith(".dist-info/WHEEL")]
        assert b"Root-Is-Purelib: true" in files[whl_meta] and b"Tag: py3-none-any" in files[whl_meta]
        entry,=[n for n in files if n.endswith(".dist-info/entry_points.txt")]
        from configparser import ConfigParser
        parser=ConfigParser();parser.read_string(files[entry].decode())
        assert parser["console_scripts"]["html2text"]=="html2text.cli:main"
        licenses=[n for n in files if n.endswith("/COPYING")]
        assert len(licenses)==1 and blob(files[licenses[0]])==PINS["COPYING"]
        expected_py={n for n in PINS if n.startswith("html2text/")} | {"html2text/_version.py"}
        actual_py={n for n in files if n.endswith(".py")}
        assert actual_py==expected_py,(actual_py,expected_py)
        for name in expected_py:
            data=files[name]
            if name in PINS:
                assert blob(data)==PINS[name]
            else:
                assert data==(src/name).read_bytes(),("published generated version differs",name)
            print("UPSTREAM_WHEEL_SOURCE",name,digest(data),len(data),flush=True)
        for name,data in files.items():
            target=wheel.joinpath(*safe(name).parts)
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
        print("UPSTREAM_WHEEL_RECORD",len(files),digest(files[record]),"pure",msg["Requires-Python"],"license",msg["License-Expression"],"entry",parser["console_scripts"]["html2text"],flush=True)
    return src,wheel
