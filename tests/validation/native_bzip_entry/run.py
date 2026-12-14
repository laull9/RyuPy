"""Linux x86_64 主机 libbz2 1.0.8 二进制路径；整文件限额缓冲，不代表独立分发。"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path
from types import SimpleNamespace
REV="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
FEATURE="native-bzip-file"
FLAG="RYUPY_TEST_BZIP_FILE"
WATCH="RYUPY_TEST_CIL_ENTRIES"
LIB=Path("/usr/lib/x86_64-linux-gnu/libbz2.so.1.0")
BEFORE,AFTER=[{"runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"886c5afb7490c9d422a105c13165747f01a9253260064d7b9b490bd379430b18","crates/ryupy-cli/Cargo.toml":"647fe7beeabe97f6a9389943b4ff6959b16890d75d725da116585ff4d36e105f","crates/ryupy-driver/Cargo.toml":"be78a0ed8d720d38f83c055352904447c8f24be000ea4216f945af42be5d6074","crates/ryupy-driver/runtime_bundle_build.rs":"c40cb749f3dbb9af95be17bd66e65acdfb7a3e929f8cb10e5c78202334ddf126","runtime/RyuPy.Runtime/PyNativeModules.cs":"f278dd70112fc82e7a799051eb4df6c7a9f16c405001f3f6cd3f381bee27de53"},{"runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"fd30fdca136f26264f2e86633b21e48869b41feb14ff71ab12ffc6584505b42b","crates/ryupy-cli/Cargo.toml":"c3fa89d14d93d6d825a353ddb5e51188bb1418f88c1f97929627b5f192a55bf2","crates/ryupy-driver/Cargo.toml":"a2b79e2370662b5f7712c9d9d2251cb9d601d7e8b3e335707aa1ca1e651c0a51","crates/ryupy-driver/runtime_bundle_build.rs":"41631937435cf80575dc25bafe5bab80b1b133fbe1ff84300f20a2e5f372c4e0","runtime/RyuPy.Runtime/PyNativeModules.cs":"315e788c56f285c0d46cf304a72749079076ae2e246b938c3f86eafd0a97aac3","runtime/RyuPy.Runtime/PyBzipFile.cs":"636f1f877df462fdcef524e2a52d66bbc3198d3d8a22f24f4bd1d5f657a0f19d"}]
SOURCE={"entry":"import bz2\nimport gzip\nfrom bz2 import BZ2File\n\ndef read_bz(path):\n    f = BZ2File(path, mode=\"rb\")\n    print(type(f) is BZ2File, f.readable(), f.writable(), f.seekable())\n    print(f.readline() == b\"A B\\n\", f.tell(), f.seek(0))\n    result = f.read()\n    print(len(result), f.tell(), f.read() == b\"\")\n    f.close()\n    f.close()\n    try:\n        f.read()\n    except ValueError:\n        print(\"closed-read\", f.closed)\n    return result\n\ndef check_streams():\n    a = read_bz(\"cp12.bz2\")\n    b = read_bz(\"cp13.bz2\")\n    print(BZ2File is bz2.BZ2File, a != b)\n    out = bz2.open(\"文件 output.bz2\", \"wb\", 1)\n    with out as stream:\n        try:\n            stream.write(\"not bytes\")\n        except TypeError:\n            print(\"binary-write\")\n        print(stream is out, stream.write(a), stream.tell())\n    out.close()\n    try:\n        out.write(b\"a\")\n    except ValueError:\n        print(\"closed-write\", out.closed)\n    with BZ2File(\"文件 output.bz2\", mode=\"ab\", compresslevel=5) as second:\n        print(second.write(b))\n    print(read_bz(\"文件 output.bz2\") == a + b)\n    with bz2.open(\"blank.bz2\", \"wb\") as blank:\n        print(blank.tell())\n    with BZ2File(\"lines.bz2\",\"rb\") as f:\n        for line in f:\n            print(len(line))\n    for path in [\"bad.bz2\", \"crc.bz2\", \"short.bz2\", \"zero.bz2\"]:\n        try:\n            with BZ2File(path) as f:\n                f.read()\n        except EOFError:\n            print(path, \"EOFError\")\n        except OSError:\n            print(path, \"OSError\")\n    try:\n        BZ2File(\"absent.bz2\")\n    except FileNotFoundError:\n        print(\"missing\")\n    try:\n        BZ2File(\"absent.bz2\", \"rt\")\n    except ValueError:\n        print(\"mode\")\n    try:\n        BZ2File(\"absent.bz2\", mode=\"wb\", compresslevel=0)\n    except ValueError:\n        print(\"level\")\n    try:\n        BZ2File(\"absent.bz2\", \"wb\", 1)\n    except TypeError:\n        print(\"keyword-only\")\n    try:\n        bz2.open(\"absent.bz2\", \"wb\", encoding=\"utf-8\")\n    except ValueError:\n        print(\"binary-text-options\")\n    try:\n        BZ2File(\"blank.bz2\", mode=\"xb\")\n    except FileExistsError:\n        print(\"exclusive\")\n    with gzip.open(\"in.gz\", \"rb\") as f:\n        payload = f.read()\n    with gzip.open(\"out.gzip\", \"wb\") as g:\n        print(\"gzip\", payload == a, g.write(payload))\n\ncheck_streams()\n"}
EXPECTED="True True False True\nTrue 4 0\n120008 120008 True\nclosed-read True\nTrue True False True\nTrue 4 0\n120008 120008 True\nclosed-read True\nTrue True\nbinary-write\nTrue 120008 120008\nclosed-write True\n120008\nTrue True False True\nTrue 4 0\n240016 240016 True\nclosed-read True\nTrue\n0\n4\n4\nbad.bz2 OSError\ncrc.bz2 OSError\nshort.bz2 EOFError\nzero.bz2 EOFError\nmissing\nmode\nlevel\nkeyword-only\nbinary-text-options\nexclusive\ngzip True 120008\n".encode()
FIXTURE="import random,bz2,gzip,sys,pathlib\np=pathlib.Path\ntag=sys.argv[1]\ndata=b'A B\\nB C\\n'+random.Random(int(tag[2:])).randbytes(120000)\np(tag+\".raw\").write_bytes(data)\nb=bz2.compress(data[:70000])+bz2.compress(data[70000:])\np(tag+\".bz2\").write_bytes(b)\nif tag==\"cp12\":\n    p(\"bad.bz2\").write_bytes(b\"junk\")\n    p(\"short.bz2\").write_bytes(b[:-1])\n    p(\"zero.bz2\").write_bytes(b\"\")\n    p(\"lines.bz2\").write_bytes(bz2.compress(data[:8]))\n    corrupt=bytearray(b);corrupt[10]^=1\n    p(\"crc.bz2\").write_bytes(corrupt)\n    p(\"in.gz\").write_bytes(gzip.compress(data,mtime=0))\n"
BACK="import bz2,gzip,pathlib,sys,hashlib\np=pathlib.Path\nbase=p(sys.argv[1])\na=(base/'cp12.raw').read_bytes()\nb=(base/'cp13.raw').read_bytes()\nassert not p('absent.bz2').exists()\nassert bz2.decompress(p(\"blank.bz2\").read_bytes())==b''\nraw=p(\"文件 output.bz2\").read_bytes()\nassert raw.startswith(b'BZh1')\nd=bz2.BZ2Decompressor()\nassert d.decompress(raw)==a and d.eof and d.unused_data.startswith(b'BZh5')\nassert bz2.decompress(d.unused_data)==b\nassert gzip.decompress(p('out.gzip').read_bytes())==a\nprint(len(raw),hashlib.sha256(raw).hexdigest(),len(a+b),hashlib.sha256(a+b).hexdigest())\n"
LAYOUT=r'''// Linux x64、宿主 libbz2 1.0.8 实验；二进制路径、整文件限额、按首次读解压，关闭时压缩。
#if NATIVE_BZIP_FILE
using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
namespace RyuPy.Runtime;

internal sealed partial class PyBzipFile : PyIOStream
{
    // Debian / Ubuntu x86_64 的明确平台依赖；不从 cwd、PATH 或用户目录找动态库。
    private const string Library = "/usr/lib/x86_64-linux-gnu/libbz2.so.1.0";
    private const int Limit = PyCompression.OutputLimit;
    private const int EncodedLimit = Limit + Limit / 100 + 601;
    [StructLayout(LayoutKind.Sequential)]
    private unsafe struct Cursor
    {
        internal byte* Input;
        internal uint AvailableIn, InLow, InHigh;
        internal byte* Output;
        internal uint AvailableOut, OutLow, OutHigh;
        internal nint State, Allocate, Free, Opaque;
    }

    [LibraryImport(Library, EntryPoint="BZ2_bzlibVersion")]
    private static partial nint Version();
    [LibraryImport(Library, EntryPoint="BZ2_bzBuffToBuffCompress")]
    private static unsafe partial int Encode(byte* dest, uint* size, byte* input, uint n, int level, int verbosity, int work);
    [LibraryImport(Library, EntryPoint="BZ2_bzDecompressInit")]
    private static unsafe partial int Start(Cursor* cursor, int verbosity, int small);
    [LibraryImport(Library, EntryPoint="BZ2_bzDecompress")]
    private static unsafe partial int Pump(Cursor* cursor);
    [LibraryImport(Library, EntryPoint="BZ2_bzDecompressEnd")]
    private static unsafe partial int End(Cursor* cursor);

    private static readonly PyFunction Factory = PyNativeFunctions.Create("BZ2File",
        ["filename","mode","compresslevel"], [null,"r",9L], 1, Open, ["pos","pos","kwonly"]);
    private static readonly PyNativeType FileType = new("BZ2File","bz2",
        (args,names,values) => PyOps.CallValue(Factory,args,names,values), value => value is PyBzipFile);

    internal static unsafe void Register()
    {
        if (!OperatingSystem.IsLinux() || RuntimeInformation.ProcessArchitecture != Architecture.X64
            || sizeof(Cursor) != 80 || PyProvider.Current is not null || !File.Exists(Library)) return;
        try
        {
            if (Marshal.PtrToStringAnsi(Version())?.StartsWith("1.0.8,",StringComparison.Ordinal) != true) return;
        }
        catch (Exception error) when (error is DllNotFoundException or EntryPointNotFoundException or BadImageFormatException)
        { return; }
        PyModules.RegisterNative("bz2",new Dictionary<string,object?>(StringComparer.Ordinal)
        {
            ["BZ2File"] = FileType,
            ["open"] = PyNativeFunctions.Create("open",["filename","mode","compresslevel","encoding","errors","newline"],
                [null,"rb",9L,PyNone.Instance,PyNone.Instance,PyNone.Instance],1,Open),
        });
    }

    private readonly FileStream file;
    private readonly MemoryStream data = new();
    private readonly int level;
    private bool decoded;
    private PyBaseException? fault;

    private PyBzipFile(FileStream source, bool read, int compression) : base(read,!read)
    { file=source; level=compression; }

    private static object? Open(object?[] args) => PyIO.Guard(() =>
    {
        string mode=PyIO.Text(args[1]);
        if (args.Length==6)
        {
            if (mode.IndexOf('t')>=0)
                throw new PyNotImplementedError("bz2.open supports binary streams only");
            for (int i=3; i<6; i++)
                if (!PyIO.IsNone(args[i])) throw new PyValueError("binary mode doesn't take text options");
        }
        long level=PyIO.Index(args[2]);
        if (level is <1 or >9) throw new PyValueError("compresslevel must be between 1 and 9");
        if (mode is not ("r" or "rb" or "w" or "wb" or "a" or "ab" or "x" or "xb"))
            throw new PyValueError($"Invalid mode: '{mode}'");
        string path=PyOsPath.Text(args[0]);
        if (path.Contains('\0')) throw new PyValueError("embedded null byte");
        if (Directory.Exists(path)) throw new PyIsADirectoryError(path);
        if (mode[0]=='x' && File.Exists(path)) throw new PyFileExistsError(path);
        bool read=mode[0]=='r';
        var creation=mode[0] switch { 'r'=>FileMode.Open, 'x'=>FileMode.CreateNew,
            'a'=>FileMode.Append, _=>FileMode.Create };
        var file=new FileStream(path,creation,read?FileAccess.Read:FileAccess.Write,FileShare.Read);
        try
        {
            if (!file.CanSeek) throw new PyUnsupportedOperation("bz2 requires a seekable file");
            return new PyBzipFile(file,read,(int)level);
        }
        catch { file.Dispose(); throw; }
    });

    public override string TypeName => "BZ2File";
    public override object? GetAttr(string name) => name=="seekable"
        ? PyNativeFunctions.Create(name,[],[],0,_=>{CheckOpen();return CanRead;}) : base.GetAttr(name);
    protected override object? ExtraAttribute(string name) => name=="__class__" ? FileType : base.ExtraAttribute(name);

    private static void Check(int status)
    {
        if (status==-3) throw new PyMemoryError("libbz2 out of memory");
        if (status is -4 or -5) throw new PyOSError("Invalid data stream");
        if (status!=0) throw new PyOSError($"libbz2 status {status}");
    }
    private static PyEOFError Truncated() =>
        new("Compressed file ended before the end-of-stream marker was reached");
    private static PyMemoryError Oversize() => new("bz2 binary file exceeds the bounded buffer limit");

    private unsafe void Decode()
    {
        if (decoded) return;
        long length=file.Length;
        if (length>EncodedLimit) throw Oversize();
        int size=(int)length;
        byte[] input=new byte[size];
        file.Position=0;
        file.ReadExactly(input);
        var chunk=new byte[32768];
        // 每成员重新初始化且在固定栈地址上调用 End，避免 pin 跨越 Python 方法。
        int offset=0,members=0;
        if (size==0) fault=Truncated();
        fixed (byte* src=input, output=chunk)
        {
            while (offset<size && fault is null)
            {
                if (++members>4096) throw new PyMemoryError("bz2 member limit exceeded");
                Cursor c=default;
                Check(Start(&c,0,0));
                try
                {
                    c.Input=src+offset;
                    c.AvailableIn=(uint)(size-offset);
                    while (true)
                    {
                        c.Output=output;
                        c.AvailableOut=(uint)chunk.Length;
                        uint before=c.AvailableIn;
                        int code=Pump(&c);
                        // 已结束的完整成员后忽略无效尾随字节，不吞掉截断的合法头。
                        if (code==-5 && offset>0) { offset=size; break; }
                        if (code!=4) Check(code);
                        int count=chunk.Length-(int)c.AvailableOut;
                        if (count>Limit-data.Length) throw Oversize();
                        data.Write(chunk,0,count);
                        if (code==4)
                        {
                            int next=size-(int)c.AvailableIn;
                            if (next<=offset) throw new PyOSError("invalid bz2 member boundary");
                            offset=next;
                            break;
                        }
                        if (count==0 && c.AvailableIn==before) { fault=Truncated(); break; }
                    }
                }
                finally { End(&c); }
            }
        }
        data.Position=0;
        decoded=true;
    }

    protected override object ReadCore(long size,bool line)
    {
        if (size==0) return new PyBytes([]);
        if (!decoded)
        {
            try { Decode(); }
            catch { data.SetLength(0); throw; }
        }
        int start=(int)data.Position, left=(int)(data.Length-start);
        int count=size<0?left:(int)Math.Min(left,size);
        byte[] bytes=data.GetBuffer();
        int nl=line?Array.IndexOf(bytes,(byte)10,start,count):-1;
        if (nl>=0) count=nl-start+1;
        if (fault is not null && nl<0 && (size<0 || size>left)) throw fault;
        data.Position+=count;
        return new PyBytes(bytes.AsSpan(start,count).ToArray());
    }
    protected override long WriteCore(object? value)
    {
        byte[] bytes=PyCompression.Bytes(value);
        if (bytes.Length>Limit-data.Length) throw Oversize();
        data.Write(bytes);
        return bytes.Length;
    }
    protected override long TellCore() => data.Position;
    protected override long SeekCore(long offset,long whence)
    {
        if (!CanRead) throw new PyUnsupportedOperation("Seeking is only supported on files open for reading");
        if (whence is <0 or >2) throw new PyValueError("Invalid value for whence");
        if (!decoded)
        {
            try { Decode(); }
            catch { data.SetLength(0); throw; }
        }
        long basis=whence==0?0:whence==1?data.Position:data.Length;
        if (fault is not null && (whence==2 || offset>data.Length-basis)) throw fault;
        return data.Position=offset>data.Length-basis?data.Length:Math.Max(0,basis+offset);
    }
    protected override long TruncateCore(long? size) => throw new PyUnsupportedOperation("truncate");

    private unsafe void Finish()
    {
        int n=(int)data.Length;
        byte[] result=new byte[n+n/100+601];
        uint size=(uint)result.Length;
        byte[] source=n==0?new byte[1]:data.GetBuffer();
        fixed (byte* input=source, output=result)
            Check(Encode(output,&size,input,(uint)n,level,0,0));
        file.Write(result,0,(int)size);
    }
    protected override void CloseCore()
    {
        try { if (CanWrite) Finish(); }
        finally { data.SetLength(0); data.Capacity=0; data.Dispose(); file.Dispose(); }
    }
}
#endif
'''
def apply():
    # 仅在隔离的诊断工作树运行，默认编译不启用 libbz2。
    from pathlib import Path
    root=Path.cwd()/'runtime/RyuPy.Runtime'
    def replace(name,before,after,n=1):
        path=root/(name+'.cs')
        s=path.read_text()
        if s.count(before)!=n: raise ValueError((name,before,s.count(before)))
        path.write_text(s.replace(before,after))
    def add(name,before,body,n=1):
        replace(name,before,'#if NATIVE_BZIP_FILE\n'+body+'\n#endif\n'+before,n)
    add('PyNativeModules','        PyModules.RegisterNative("gzip", PyCompression.GzipAttributes());',
        '        if (Environment.GetEnvironmentVariable("RYUPY_TEST_BZIP_FILE") == "1")\n            PyBzipFile.Register();')
    def edit(file,anchor,extra):
        p=Path(file)
        data=p.read_text()
        assert data.count(anchor)==1
        p.write_text(data.replace(anchor,anchor+extra))
    edit("crates/ryupy-cli/Cargo.toml","[features]\n",'native-bzip-file = ["ryupy-driver/native-bzip-file"]\n')
    edit("crates/ryupy-driver/Cargo.toml","[features]\n",'native-bzip-file = []\n')
    edit("crates/ryupy-driver/runtime_bundle_build.rs",'        .arg("build")\n',
    "        .arg(if cfg!(feature = \"native-bzip-file\") {\n            \"-p:NativeBzipFile=true\"\n        } else {\n            \"-p:NativeBzipFile=false\"\n        })\n")
    edit(root/"RyuPy.Runtime.csproj",'<TargetFramework>net10.0</TargetFramework>\n',
    "    <DefineConstants Condition=\"'$(NativeBzipFile)' == 'true'\">$(DefineConstants);NATIVE_BZIP_FILE;CIL_ENTRY_PROBE</DefineConstants>\n")
    (root/"PyBzipFile.cs").write_text(LAYOUT)


def digest(data):
    return hashlib.sha256(data).hexdigest()

def sha(p):
    with Path(p).open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()

def check_source(table):
    for name,d in table.items():
        assert not Path(name).is_symlink() and sha(name)==d,name

def save():
    (OUT/"summary.json").write_text(json.dumps(report,indent=2))
    print(report["stage"],report["status"],flush=True)


def make_inputs(work):
    for p in (OUT/"fixtures").iterdir():
        if p.suffix in (".bz2",".gz"):
            shutil.copyfile(p,work/p.name)
            assert sha(work/p.name)==report["fixtures"][p.name]

def readers(work,folder):
    receipts=[]
    for tag,python in [("cp12",sys.executable),("cp13",os.environ["CP13"])]:
        p=subprocess.run([python,"-ISB","-c",BACK,OUT/"fixtures"],cwd=work,capture_output=True,timeout=60)
        (folder/(tag+".decode.stdout")).write_bytes(p.stdout)
        (folder/(tag+".decode.stderr")).write_bytes(p.stderr)
        assert p.returncode==0 and not p.stderr
        receipts.append(p.stdout.decode().strip())
    assert receipts[0]==receipts[1]
    return receipts[0]

def oracle():
    fixtures=OUT/"fixtures"
    fixtures.mkdir()
    for tag,python,version in [("cp12",sys.executable,"3.12.13"),("cp13",os.environ["CP13"],"3.13.5")]:
        assert subprocess.check_output([python,"-ISB","-c","import sys; print(sys.implementation.name, sys.version.split()[0])"],text=True).strip()=="cpython "+version
        report["tools"][tag]=sha(python)
        subprocess.run([python,"-ISB","-c",FIXTURE,tag],cwd=fixtures,timeout=60,check=True)
    report["fixtures"]={p.name:sha(p) for p in fixtures.iterdir()}
    folder=OUT/"entry"
    folder.mkdir()
    source=SOURCE["entry"]
    (folder/"input.source").write_text(source)
    report["source"]["entry"]={"source":digest(source.encode()),"oracle":digest(EXPECTED)}
    for tag,python in [("cp12",sys.executable),("cp13",os.environ["CP13"])]:
        with tempfile.TemporaryDirectory() as w:
            make_inputs(Path(w))
            script=Path(w)/"entry.py"
            script.write_text(source)
            p=subprocess.run([python,"-ISB",script],cwd=w,capture_output=True,timeout=60)
            (folder/(tag+".stdout")).write_bytes(p.stdout)
            (folder/(tag+".stderr")).write_bytes(p.stderr)
            assert p.returncode==0 and not p.stderr and p.stdout==EXPECTED
            r=folder/tag
            r.mkdir()
            report["source"]["entry"][tag+"_decoded"]=readers(w,r)

def bundle():
    global cli
    target=Path(os.environ["CARGO_TARGET_DIR"]).resolve()
    assert not target.exists()
    cargo=["cargo","build","--locked","-p","ryupy-cli","--features",FEATURE,"--message-format=json-render-diagnostics"]
    report["cargo"]=cargo
    save()
    log=OUT/"cargo.jsonl"
    with log.open("wb") as stream:
        subprocess.run(cargo,stdout=stream,check=True,timeout=1800)
    rows=[json.loads(x) for x in log.read_text().splitlines()]
    assert rows[-1]["reason"]=="build-finished" and rows[-1]["success"]
    [clirow]=[r for r in rows if r.get("executable") and r["target"]["name"]=="ryupy"]
    cli=Path(clirow["executable"]).resolve(strict=True)
    assert cli==target/"debug/ryupy"
    [driver]=[r for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]=="ryupy_driver"]
    for key,row in [("cli",clirow),("driver",driver)]:
        report[key+"_features"]=row["features"]
        assert set(row["features"])=={FEATURE},row["features"]
    [build]=[r for r in rows if r.get("reason")=="build-script-executed" and r["package_id"]==driver["package_id"]]
    out=Path(build["out_dir"]).resolve(strict=True)
    assert out.is_relative_to(target)
    payload=out/"runtime_payload.rs"
    shutil.copyfile(payload,OUT/payload.name)
    [runtime]=re.findall(r'\("RyuPy\.Runtime\.dll", include_bytes!\("([^"]+)"\)\),',payload.read_text())
    dll=Path(runtime)
    assert not dll.is_symlink() and dll.resolve(strict=True)==out/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    blob=dll.read_bytes()
    assert b"PyBzipFile\x00" in blob and b"CilEntryProbe\x00" in blob
    assert blob in cli.read_bytes()
    report.update(runtime_sha256=digest(blob),runtime_payload_sha256=sha(payload),cli_sha256=sha(cli),cargo_log_sha256=sha(log))
    check_source(AFTER)
    assert git("rev-parse","HEAD")==REV
    assert set(git("diff","--name-only").splitlines())==set(BEFORE)
    assert set(git("ls-files","--others","--exclude-standard").splitlines())==set(AFTER)-set(BEFORE)
    save()

def ilc_witness(build,log,main,evidence,source_sha):
    [pe]=[Path(line.partition("：")[2]) for line in log.splitlines() if line.startswith("CIL 中间产物：")]
    assert pe.name==main.stem+".dll" and pe.resolve(strict=True).is_relative_to(build)
    staged=pe.parent/"RyuPy.Runtime.dll"
    assert digest(staged.read_bytes())==report["runtime_sha256"]
    [rsp]=[p for p in build.rglob("*.ilc.rsp") if p.name.startswith("RyuPyAotHost_")]
    [host]=[p for p in rsp.parents if p.is_relative_to(build) and (p/"Host.csproj").is_file()]
    assert subprocess.check_output(["dotnet","--version"],cwd=host,text=True,env=env).strip()=="10.0.403"
    if (host/"sdk.version").exists():
        assert (host/"sdk.version").read_text(encoding="utf-8-sig").strip()=="10.0.403"
    shutil.copyfile(rsp,evidence/"actual.ilc.rsp")
    inputs={}
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        arg=line.strip()
        if not arg.startswith("-r:"):
            continue
        item=Path(arg[3:].strip('"'))
        if item.name not in (pe.name,staged.name):
            continue
        assert item.name not in inputs
        actual=host/item
        assert actual.is_file() and not actual.is_symlink()
        sha=digest(actual.read_bytes())
        assert sha==digest((pe.parent/item.name).read_bytes())
        inputs[item.name]={"ref":str(actual),"sha256":sha}
    assert set(inputs)=={pe.name,staged.name}
    witness=dict(inputs=inputs,rsp_sha256=digest(rsp.read_bytes()),managed=digest(pe.read_bytes()),
                 runtime=report["runtime_sha256"],source_sha256=source_sha)
    (evidence/"ilc.json").write_text(json.dumps(witness,indent=2))
    return witness


def entries(file):
    rows=[json.loads(s) for s in file.read_text().splitlines()]
    assert rows and any(r["kind"]=="module" for r in rows)
    assert not any(r["kind"]=="native-template" for r in rows)
    return rows


def masked(exe,work,active,folder,row):
    # 独立非特权 proot 路径映射模拟缺少文件；系统库保持原样。
    row["missing_host"]="untested"
    proot=shutil.which("proot")
    if not proot: return
    shadow=work/"empty-lib"
    shadow.mkdir()
    child={**active,"PROOT_NO_SECCOMP":"1"}
    cmd=[proot,"-b",str(shadow)+":"+str(LIB.resolve(strict=True))+"!"]
    test=run_process([*cmd,"/usr/bin/test","!","-f",str(LIB)],work,child,folder/"mask-test",30,folder,check=False)
    if test["failure"] or test["exit"]!=0: return
    check=run_process([*cmd,"/usr/bin/test","-d",str(LIB)],work,child,folder/"mask-dir",30,folder,check=False)
    if check["failure"] or check["exit"]!=0: return
    p=run_process([*cmd,exe],work,child,folder/"masked",90,folder,check=False)
    out,err=streams(folder,"masked")
    assert not p["failure"] and p["exit"]==1 and not out and b"ModuleNotFoundError: No module named 'bz2'" in err
    assert sha(LIB)==report["host"]["sha256"] and sha(exe)==row["image"]
    row["missing_host"]="same executable, target masked by proot, explicit ModuleNotFoundError"

def childrun(name,mode,folder,work,exe,row):
    watch=folder/"on.jsonl"
    clean={"HOME":str(work),"TMPDIR":str(work),"PATH":"","LC_ALL":"C.UTF-8",
           "PYTHONHOME":"/absent","PYTHONPATH":"/absent"}
    if mode=="jit": clean["DOTNET_ROOT"]=os.environ["DOTNET_ROOT"]
    make_inputs(work)
    off=run_process([exe],work,clean,folder/"off",90,folder,check=False)
    out,err=streams(folder,"off")
    assert not off["failure"] and off["exit"]==1 and not out and b"ModuleNotFoundError: No module named 'bz2'" in err
    row["same_image_off"]="module absent"
    active={**clean,FLAG:"1"}
    proc=run_process([exe],work,{**active,WATCH:str(watch)},folder/"on",90,folder,check=False)
    out,err=streams(folder,"on")
    row.update(exit=proc["exit"],stdout=digest(out),stderr=digest(err),diagnostic=err.decode(errors="replace")[:1600])
    save()
    assert not proc["failure"] and sha(exe)==row["image"]
    rows=entries(watch)
    assert proc["exit"]==0 and not err and out==EXPECTED,(out,err)
    from collections import Counter
    calls=Counter(r["qualname"] for r in rows if r["kind"]=="function")
    assert calls["check_streams"]==1 and calls["read_bz"]==3,calls
    row["calls"]=dict(calls)
    row["unknown_entries"]=sum(r["kind"]=="unknown" for r in rows)
    row["cross_read"]=readers(work,folder)
    for fn in ["文件 output.bz2","out.gzip","blank.bz2"]:
        shutil.copyfile(work/fn,folder/fn)
        (work/fn).unlink()
    loaded=run_process([exe],work,{**active,"LD_DEBUG":"libs,files","LD_DEBUG_OUTPUT":str(work/"loader")},folder/"loaded",90,folder,check=False)
    raw=b"".join(p.read_bytes() for p in work.glob("loader.*"))
    (folder/"loader.log").write_bytes(raw)
    assert not loaded["failure"] and loaded["exit"]==0 and streams(folder,"loaded")== (out,err)
    assert b"transferring control:" in raw and b"libc.so" in raw
    assert all(x not in raw.lower() for x in (b"libpython",b"ryupy.cpython",b"cpython-provider"))
    assert any(("calling init: "+str(p)).encode() in raw for p in (LIB,LIB.resolve(strict=True)))
    assert sha(LIB)==report["host"]["sha256"] and sha(exe)==row["image"]
    r=folder/"loaded-check"
    r.mkdir()
    assert readers(work,r)==row["cross_read"]
    masked(exe,work,active,folder,row)
    row["status"]="matched"

def measure(name,mode):
    folder=OUT/name/mode
    folder.mkdir()
    row=report["runs"][name+"-"+mode]={"status":"preparing"}
    with tempfile.TemporaryDirectory(prefix="移动 Bzip ") as moved:
        dest=Path(moved)/"published"
        empty=Path(moved)/"empty"
        empty.mkdir()
        with tempfile.TemporaryDirectory(prefix="build-") as td:
            w=Path(td)
            main=w/"entry.py"
            main.write_text(SOURCE[name])
            build=w/"out"
            argv=[cli,"--native","build",main,"-o",build]
            if mode=="onefile":argv.append("--onefile")
            p=run_process(argv,w,env,folder/"build",1200,folder,check=False)
            err=streams(folder,"build")[1]
            assert sha(main)==report["source"][name]["source"] and sha(cli)==report["cli_sha256"]
            status,detail=build_status(p,err)
            row.update(build=status,build_diag=detail)
            if status!="built":
                print(err.decode(errors="replace")[:2500],flush=True)
                raise AssertionError((name,mode,detail))
            if mode=="jit":
                layout=built_product(err,build,"entry","jit")
                exe=layout.entry
                assert sha(layout.data/"RyuPy.Runtime.dll")==report["runtime_sha256"]
                row["runtime"]=report["runtime_sha256"]
                row["managed"]=sha(layout.data/"entry.dll")
            else:
                row["ilc"]=ilc_witness(build,err.decode(),main,folder,sha(main))
                exe=verified_native(build,SimpleNamespace(name="entry"),err,mode="onefile")
                assert list(exe.parent.iterdir())==[exe]
                dist=build/"entry.dist"
                assert dist.is_dir() and not any(p.suffix.lower() in (".py",".pyc") or "python" in p.name.lower() for p in dist.rglob("*"))
            assert exe.name=="entry" and not exe.is_symlink()
            row["image"]=sha(exe)
            shutil.move(exe.parent,dest)
        assert not w.exists() and not main.exists() and not build.exists()
        for file in dest.rglob("*"):
            assert not file.is_symlink() and file.suffix.lower() not in (".py",".pyc") and "python" not in file.name.lower(),file
        target=dest/"entry"
        assert target.read_bytes()[:4]==b"\x7fELF" and sha(target)==row["image"]
        if mode=="jit":
            assert sha(dest/"internal/RyuPy.Runtime.dll")==row["runtime"]
            assert sha(dest/"internal/entry.dll")==row["managed"]
        row["relocated"]=True
        childrun(name,mode,folder,empty,target,row)
    save()

def run():
    global env
    assert not OUT.is_relative_to(ROOT) and FLAG not in os.environ and WATCH not in os.environ
    assert "RYUPY_RUNTIME_DIR" not in os.environ and "RYUPY_TEST_UUID_VALUES" not in os.environ
    assert git("rev-parse","HEAD")==REV and not git("status","--porcelain")
    report.update(tree=git("rev-parse","HEAD^{tree}"),gate=sha(__file__),carrier=os.environ["GITHUB_SHA"])
    for name in ("cargo","rustc","dotnet","uv"):
        tool=Path(shutil.which(name)).resolve(strict=True)
        report["tools"][name]=dict(sha256=sha(tool),version=subprocess.check_output([name,"--version"],text=True).strip())
    assert report["tools"]["dotnet"]["version"]=="10.0.403"
    assert report["tools"]["rustc"]["version"].startswith("rustc 1.99.1 ")
    assert report["tools"]["uv"]["version"].startswith("uv 0.13.4")
    check_source(BEFORE)
    report["base_blobs"]={p:git("rev-parse","HEAD:"+p) for p in BEFORE}
    report["host"]=dict(path=str(LIB),resolved=str(LIB.resolve(strict=True)),sha256=sha(LIB),
                        package=subprocess.check_output(["dpkg-query","-W","libbz2-1.0"],text=True).strip())
    report["stage"]="dual-cpython"
    save()
    oracle()
    report["stage"]="scratch overlay"
    save()
    apply()
    check_source(AFTER)
    report["overlay_sha256"]=AFTER
    (OUT/"overlay.diff").write_bytes(subprocess.check_output(["git","diff","--no-ext-diff"]))
    (OUT/"PyBzipFile.cs").write_text(LAYOUT)
    report["stage"]="cargo+embedded"
    bundle()
    env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","DOTNET_ROOT","MSBUILDDISABLENODEREUSE","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    failed=[]
    for name in SOURCE:
        report["stage"]="jit-"+name
        save()
        try: measure(name,"jit")
        except Exception:
            traceback.print_exc()
            report["runs"].setdefault(name+"-jit",{})["status"]="unverified"
            failed.append(name)
            save()
    assert not failed,("AOT skipped",failed)
    report["stage"]="onefile"
    save()
    measure("entry","onefile")
    check_source(AFTER)
    report.update(stage="done",status="bounded-user-entry-only")

if __name__=="__main__":
    assert __debug__ and sys.version_info[:3]==(3,12,13)
    ROOT=Path.cwd()
    OUT=Path(sys.argv[1]).resolve()
    OUT.mkdir()
    sys.path.insert(0,str(ROOT/"tests"))
    sys.path.insert(0,str(ROOT/"tests/cpython"))
    from run_projects_onefile import build_status,run_process,streams,verified_native,host_rid
    from support import built_product
    assert host_rid()=="linux-x64"
    report=dict(base=REV,status="pending",stage="initial",tools={},source={},runs={},full_bz2=False,networkx=False)
    try:
        run()
    except Exception:
        report.update(status="failed",error=traceback.format_exc()[-1800:])
        raise
    finally:
        save()
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as md:
            print("### Bzip native layout:",report["stage"],report["status"],file=md)
            print("Base:",REV,"; trial overlay only. Host libbz2 required; no text mode, full bz2, streaming or project result.",file=md)
            for k,v in report["runs"].items(): print("*",k,v.get("status"),"missing host:",v.get("missing_host","untested"),file=md)
