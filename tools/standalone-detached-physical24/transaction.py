"""Actual standalone selected-symbol transaction controls on a private temp root."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
PROXY = """#!/usr/bin/env python3
from pathlib import Path
import os, subprocess, sys
args=sys.argv[1:]
if not args or args[0] != 'publish' or Path(args[1]).name != 'Host.csproj':
    os.execv(os.environ['SDK'],[os.environ['SDK'],*args])
subprocess.run([os.environ['SDK'],*args],check=True)
folder=Path(args[args.index('-o')+1]).resolve()
root=Path(os.environ['SCRATCH']).resolve()
assert folder.is_relative_to(root)
debug,=folder.glob('RyuPyAotHost_*.dbg')
mode=os.environ['FAULT']
if mode=='crc':
    with debug.open('r+b') as f:
        f.seek(-1,2);v=f.read(1)[0];f.seek(-1,2);f.write(bytes([v^1]))
elif mode=='entry':
    with debug.with_suffix('').open('ab') as f:f.write(b'!')
elif mode=='race':
    target=root/'out/app.detached'
    target.mkdir()
    (target/'late-user').write_bytes(b'late-owned')
elif mode=='extra':
    (folder/'user-data.dbg').write_bytes(b'user sidecar, not SDK debug')
    (folder/'extra-LICENSE.txt').write_bytes(b'preserve this ordinary sidecar')
else: raise AssertionError(mode)
Path(os.environ['MARK']).write_text(debug.name)
"""
def inventory(root):
    result={}
    for p in root.rglob('*'):
        assert not p.is_symlink()
        if p.is_file():
            result[p.relative_to(root).as_posix()]=(hashlib.sha256(p.read_bytes()).hexdigest(),stat.S_IMODE(p.stat().st_mode))
        else: assert p.is_dir()
    return result
def run(cli,*args,root,env=None,timeout=1200):
    return subprocess.run([cli,*args],cwd=root,env=env,capture_output=True,timeout=timeout)
def manifest(dist):
    return json.loads((dist/'internal/ryupy-artifact.json').read_bytes())
def no_source_run(exe,cwd):
    cwd.mkdir();tmp=cwd/'tmp';tmp.mkdir()
    p=subprocess.run([exe],cwd=cwd,env=dict(PATH='',HOME=str(cwd),TMPDIR=str(tmp),PYTHONHOME='/invalid',PYTHONPATH='/invalid',DOTNET_ROOT='/invalid',LC_ALL='C.UTF-8'),capture_output=True,timeout=60)
    assert (p.returncode,p.stdout,p.stderr)==(0,b'987654\n',b''),p.stderr
    assert not list(tmp.iterdir())
def main(cli):
    with tempfile.TemporaryDirectory(prefix='standalone-kit-transaction-') as temp:
        root=Path(temp).resolve()
        src=root/'app.py';src.write_text('print(987654)\n')
        out=root/'out'
        default=[src,'--native','--mode','standalone','-o',out]
        explicit=[src,'--native','--mode','standalone','--standalone-symbols','detached','-o',out]
        initial=run(cli,*default,root=root)
        assert initial.returncode==0,initial.stderr
        original=out/'app.dist';default_inv=inventory(original)
        old_build,=list((out/'app.build').glob('attempt-*'))
        assert sorted(p.name for p in original.iterdir())==['app','internal']
        old_dbg,=[r['relative_path'] for r in manifest(original)['artifacts'] if r['relative_path'].startswith('internal/RyuPyAotHost_') and r['relative_path'].endswith('.dbg')]
        assert (original/old_dbg).is_file()
        print('ACTUAL_DEFAULT_STANDALONE_UNCHANGED', sorted(default_inv),flush=True)
        target=out/'app.detached'
        for mode in ('directory','file','dangling'):
            if mode=='directory':
                target.mkdir();(target/'user').write_bytes(b'keep')
            elif mode=='file':target.write_bytes(b'user-owned')
            else:target.symlink_to(root/'absent')
            before=set(out.iterdir())
            p=run(cli,*explicit,root=root,timeout=60)
            assert p.returncode and '独立套件已存在'.encode() in p.stderr,(mode,p.stderr)
            assert inventory(original)==default_inv and set(out.iterdir())==before
            if mode=='directory':
                assert (target/'user').read_bytes()==b'keep'
                shutil.rmtree(target)
            elif mode=='file':
                assert target.read_bytes()==b'user-owned';target.unlink()
            else:
                assert target.is_symlink() and not target.exists();target.unlink()
            print('STANDALONE_PREEXISTING_TARGET_UNCHANGED',mode,flush=True)
        proxy=root/'dotnet-proxy';proxy.write_text(PROXY);proxy.chmod(0o700)
        sdk=shutil.which('dotnet');assert sdk
        for mode in ('crc','entry','race','extra'):
            mark=root/('mark-'+mode)
            prior=set(out.glob('.ryupy-standalone-symbols-*.build'))
            p=run(cli,*explicit,root=root,env=dict(os.environ,DOTNET=str(proxy),SDK=sdk,SCRATCH=str(root),MARK=str(mark),FAULT=mode))
            assert mark.is_file(),(mode,p.stderr)
            work,=set(out.glob('.ryupy-standalone-symbols-*.build'))-prior
            complete=work/'app.dist';name=mark.read_text()
            assert (complete/'internal'/name).is_file()
            assert inventory(original)==default_inv and old_build.is_dir()
            if mode=='crc':
                assert p.returncode and 'GNU debuglink 名称或 CRC'.encode() in p.stderr,p.stderr
                assert not os.path.lexists(target),list(out.iterdir())
                print('STANDALONE_BAD_CRC_PRIVATE_COMPLETE_RETAINED',work.name,flush=True)
            elif mode=='entry':
                assert p.returncode and 'SDK / canonical 发布 / 交付目录不是同一调试对'.encode() in p.stderr,p.stderr
                assert not os.path.lexists(target)
                print('STANDALONE_SAME_NOTE_DIFFERENT_ENTRY_BYTES_REFUSED',work.name,flush=True)
            elif mode=='race':
                assert p.returncode and '独立符号套件提交失败'.encode() in p.stderr,p.stderr
                assert sorted(x.name for x in target.iterdir())==['late-user'] and (target/'late-user').read_bytes()==b'late-owned'
                # Verified but uncommitted complete candidate remains private.
                candidate=work/'release'
                assert sorted(x.name for x in candidate.iterdir())==['app.dist','symbols']
                assert (candidate/'symbols/pair.json').is_file() and (candidate/'app.dist/app').is_file()
                assert not (candidate/'app.dist/internal'/name).exists() and (complete/'internal'/name).is_file()
                print('STANDALONE_LATE_TARGET_REFUSED_BOTH_PRIVATE',work.name,flush=True)
                target.rename(root/'late-owned-preserved')
            else:
                assert p.returncode==0,p.stderr
                dist=target/'app.dist';kit=target/'symbols'
                assert sorted(x.name for x in target.iterdir())==['app.dist','symbols']
                assert not (dist/'internal'/name).exists()
                assert (dist/'internal/user-data.dbg').read_bytes()==b'user sidecar, not SDK debug'
                assert (dist/'internal/extra-LICENSE.txt').read_bytes()==b'preserve this ordinary sidecar'
                rec=json.loads((kit/'pair.json').read_bytes())
                assert rec['detached']['relative_path']=='internal/'+name
                full=manifest(complete);reduced=manifest(dist)
                full['artifacts'].remove(rec['detached']);assert full==reduced
                before=inventory(complete);after=inventory(dist)
                assert set(before)-set(after)=={'internal/'+name}
                assert all(after[k]==before[k] for k in after if k!='internal/ryupy-artifact.json')
                assert (kit/'image'/name).read_bytes()==(complete/'internal'/name).read_bytes()
                repeat=run(cli,*explicit,root=root,timeout=60)
                assert repeat.returncode and inventory(dist)==after and inventory(original)==default_inv
                moved=root/'直接运行 搬迁';shutil.move(dist,moved)
                private=root/'离线符号';shutil.move(kit,private)
                print('STANDALONE_SELECTED_ONLY_OTHER_DEBUG_AND_LICENSE_RETAINED',name,flush=True)
        # Old onefile explicit kit still uses existing schema/layout; use independent output.
        old_out=root/'old-onefile'
        r=run(cli,src,'--native','--onefile','--onefile-symbols','detached','-o',old_out,root=root)
        assert r.returncode==0,r.stderr
        old_kit=old_out/'app.detached';assert sorted(x.name for x in old_kit.iterdir())==['onefile','symbols']
        record=json.loads((old_kit/'symbols/pair.json').read_bytes());assert record['schema']==2
        old_shell=root/'原单文件'/'app';old_shell.parent.mkdir();shutil.copy2(old_kit/'onefile/app',old_shell)
        shutil.rmtree(out);shutil.rmtree(old_out);src.unlink();assert not src.exists()
        no_source_run(moved/'app',root/'run-new')
        no_source_run(old_shell,root/'run-old-onefile')
        rec=json.loads((private/'pair.json').read_bytes())
        for name in ('app',rec['elf']['debuglink']):
            lines=subprocess.check_output(['addr2line','-f','-e',private/'image'/name,rec['elf']['address']],text=True).splitlines()
            assert lines[0]==rec['elf']['symbol'] and '/Program.cs:1' in lines[1]
        print('STANDALONE_NEW_AND_OLD_ONEFILE_REAL_MOVED',flush=True)
if __name__=='__main__':main(Path(sys.argv[1]).resolve(strict=True))
