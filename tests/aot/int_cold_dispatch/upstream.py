"""原始 sdist 全字节保持；未达外部消费者不得冒称兼容或算分。"""
import hashlib,os,shutil,subprocess,sys,tarfile,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native

def main():
    old,new,cp39,archive,proof=map(lambda x:Path(x).resolve(),sys.argv[1:])
    assert hashlib.sha256(archive.read_bytes()).hexdigest()=="25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88"
    with tarfile.open(archive) as f:
        rootname="sortedcontainers-2.4.0/sortedcontainers/"
        sources={m.name[len(rootname):]:f.extractfile(m).read() for m in f.getmembers() if m.isfile() and m.name.startswith(rootname) and m.name.endswith(".py")}
    assert len(sources)==4 and all("/" not in name for name in sources)
    env={k:os.environ[k] for k in ("PATH","HOME","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
    for label,fixture in (("app",HERE/"consumer.py"),("fixed",HERE.parents[1]/"projects/entries/sortedcontainers_sample.py")):
        case=proof/label;case.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            def inputs(root):
                root.mkdir();p=root/"sortedcontainers";p.mkdir()
                for name,data in sources.items(): (p/name).write_bytes(data)
                src=root/"main.py";shutil.copyfile(fixture,src);return src
            src=inputs(base/"cp")
            rows=[subprocess.run([exe,"-BES",src],cwd=src.parent,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert all(r.returncode==0 and not r.stderr for r in rows) and rows[0].stdout==rows[1].stdout
            oracle=rows[0].stdout; verdicts=[]
            for arm,cli in (("old",old),("new",new)):
                evidence=case/arm/"evidence";evidence.mkdir(parents=True)
                root=base/"workspace";src=inputs(root)
                result=native.run_process([cli,"--native","run",src],root,env,evidence/"jit",120,evidence,check=False)
                stdout,stderr=native.streams(evidence,"jit")
                assert result["failure"] is None and result["exit"] in (0,1)
                assert all((root/"sortedcontainers"/name).read_bytes()==data for name,data in sources.items())
                build,exe=native.build(cli,src,[],root/"out",evidence,env)
                if exe is None:
                    assert build["status"]=="unsupported" and not stdout and result["exit"]==1
                    verdict=("compile-reject",build["detail"])
                    shutil.rmtree(root)
                else:
                    row,streams=native.relocate(exe,root,evidence)
                    assert row["failure"] is None
                    assert (row["exit"],*streams)==(result["exit"],stdout,stderr),(row,streams,stdout,stderr)
                    if result["exit"]==0:
                        assert stdout==oracle and stderr==b""
                        verdict=("match","")
                    else:
                        assert stderr and not stdout
                        verdict=("runtime-reject",stderr.decode().splitlines()[-1])
                verdicts.append(verdict)
                print("原版",label,arm,verdict,len(oracle),"CP 字节",flush=True)
            assert verdicts[0]==verdicts[1],verdicts
if __name__=="__main__": main()
