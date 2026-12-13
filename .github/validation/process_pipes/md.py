"""可选后置见证：仅真实包，输入始终为固定 UTF-8，独立捕获输出字节。"""
from pathlib import Path
import hashlib,os,subprocess,tarfile

def sha(data):return hashlib.sha256(data).hexdigest()

def files(root):
    archive=root/"Markdown-3.5.2.tar.gz"
    assert sha(archive.read_bytes())=="e1ac7b3dc550ee80e602e71c1d168002f062e49f1b11e26a36264dafd4df2ef8"
    with tarfile.open(archive) as package:
        inputs={m.name.split("/",1)[1]:package.extractfile(m).read() for m in package
                if m.isfile() and "/" in m.name}
    src={p:v for p,v in inputs.items() if p.startswith("markdown/") and p.endswith(".py")}
    assert len(src)==33 and sha("".join(sha(v)+"  "+p+"\n" for p,v in sorted(src.items())).encode())=="e528448e31f490fb74ea89e2badfd76be207127f7578a41c30e9e878cbdb81e4"
    assert sha(src["markdown/__main__.py"])=="8a79c507146ac0f04dc46d7384a92d2638b86e744ab55c9861ddf4203d774dcc"
    return src

def reference(root,record):
    path=root/"original"
    inputs=files(root)
    assert all((path/f).read_bytes()==d for f,d in inputs.items())
    refs={}
    for encoding,payload in (("ascii", b"<p>&#233;&#28450;&#128578;</p>"),("latin-1", b"<p>\xe9&#28450;&#128578;</p>")):
        for env in ("OLDER","CP"):
            run=subprocess.run([os.environ[env],"-BS",path/"markdown/__main__.py","-e",encoding,"-o","html"],
                               capture_output=True,input="é漢🙂\n".encode(),timeout=30,
                               env=dict(PATH="",PYTHONPATH=str(path),PYTHONIOENCODING="utf-8",LC_ALL="C.UTF-8"))
            assert (run.returncode,run.stdout,run.stderr)==(0,payload,b"")
            record(dict(oracle=env,encoding=encoding,bytes=len(payload),stdout=sha(payload)))
        refs[encoding]=(0,payload,b"")
    # 自己新建的暂存源码只移到不可见的隔离区；不是删除或证明二进制不含源码。
    path.rename(root/"held-source")
    return refs

if __name__=="__main__":
    assert __debug__
    root=Path(os.environ["PIPE_GATE_DIR"])
    dest=root/"original"
    dest.mkdir()
    for name,payload in files(root).items():
        p=dest/name
        assert p.resolve().is_relative_to(dest.resolve())
        p.parent.mkdir(parents=True,exist_ok=True)
        with p.open("xb") as out:out.write(payload)
