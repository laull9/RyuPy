"""完整原版 contextlib 独立定位：异步编译覆盖与一个同步方法的执行分开记录。"""
from pathlib import Path
import contextlib, hashlib, shutil, subprocess, sys, tempfile

def main():
    runtime=Path(sys.argv[1]).resolve()
    baseline=Path(contextlib.__file__)
    assert hashlib.sha256(baseline.read_bytes()).hexdigest()=="8b7a477f978a8532852fd81e241c78182516bc4975d672d580a5848a76e11eb6"
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        destination=root/"full_contextlib_ref.py";shutil.copyfile(baseline,destination)
        assert baseline.read_bytes()==destination.read_bytes()
        entry=root/"main.py"
        entry.write_text("""from full_contextlib_ref import ExitStack
class Session:
    def __enter__(self): return self
    def __exit__(self,t,v,b): print("exit",t is None); return False
def done(x): print("callback",x)
with ExitStack() as cleanup:
    cleanup.enter_context(Session()); cleanup.callback(done,4)
""")
        cp=subprocess.run([sys.executable,entry],cwd=root,capture_output=True,check=True)
        assert cp.stdout==b"callback 4\nexit True\n" and not cp.stderr
        result=subprocess.run([runtime,"--native","run",entry],cwd=root,capture_output=True,timeout=120)
        if result.returncode==0:
            assert result.stdout==cp.stdout and not result.stderr
            print("完整原版 contextlib 同步入口逐字节对齐；不代表全部 API")
        else:
            message=result.stderr.decode()
            assert "E0100" in message and "full_contextlib_ref.py:45:5" in message and "native-coroutines" in message,message[:800]
            print("完整原版 contextlib 未通过，独立第一处：45:5 async __aenter__，未计分")
if __name__=="__main__": main()
