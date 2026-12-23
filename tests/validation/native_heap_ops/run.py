"""隔离的 heapq 三操作实验。只消费实际 Python 输入和内嵌 Runtime，不参与产品发布。"""
import ast, hashlib, json, os, re, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path
from types import SimpleNamespace

REV="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
FEATURE="native-heap-ops"
FLAG="RYUPY_TEST_HEAP_OPS"
WATCH="RYUPY_TEST_CIL_ENTRIES"
BEFORE,AFTER=[{"crates/ryupy-cli/Cargo.toml":"647fe7beeabe97f6a9389943b4ff6959b16890d75d725da116585ff4d36e105f","crates/ryupy-driver/Cargo.toml":"be78a0ed8d720d38f83c055352904447c8f24be000ea4216f945af42be5d6074","crates/ryupy-driver/runtime_bundle_build.rs":"c40cb749f3dbb9af95be17bd66e65acdfb7a3e929f8cb10e5c78202334ddf126","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"886c5afb7490c9d422a105c13165747f01a9253260064d7b9b490bd379430b18","runtime/RyuPy.Runtime/PyNativeModules.cs":"f278dd70112fc82e7a799051eb4df6c7a9f16c405001f3f6cd3f381bee27de53"},{"crates/ryupy-cli/Cargo.toml":"4ccb0fe6ef3a9eff4cabd59c8a6949939e38337656af41c68a0af276386880c3","crates/ryupy-driver/Cargo.toml":"8dc62938ce1cc4837b8771de3e2d259f3627f19b448a48bac55997bed8389096","crates/ryupy-driver/runtime_bundle_build.rs":"105b0aa37115eb6fe69c605571f1f2d2651eb46a1ada9d7bca0316c8c29c9d14","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"03beb014fe9c6daba648bc94797d1e286b8908da76b9887c7c68f8a68961984d","runtime/RyuPy.Runtime/PyNativeModules.cs":"9f86ce0c0b70da935ffb3bfb15fc25f7ca07ff69700001974c719b27e8ea6c7e","runtime/RyuPy.Runtime/PyHeapOps.cs":"90831c394aecbdc03c195f8d6deaefd57ef9668e0e2fe77453d0864e1832a1f8"}]
SOURCE={"entry":"import heapq\nfrom heapq import heappush, heappop, heapify\nprint(heappush is heapq.heappush, heappop is heapq.heappop, heapify is heapq.heapify)\nh = [5, 3, 4, -1, 3, 9]\nalias = h\nprint(heapify(h), h, h is alias)\nprint(heappush(h, -2), alias)\nprint(heappop(h), alias)\nwhile h:\n    print(heappop(h), h)\ntry:\n    heappop(h)\nexcept IndexError as e:\n    print(str(e))\ntry:\n    heappush((), 3)\nexcept TypeError as e:\n    print(str(e))\ntry:\n    heapify(())\nexcept TypeError as e:\n    print(str(e))\ntry:\n    heappop(())\nexcept TypeError as e:\n    print(str(e))\ntry:\n    heappush(heap=h, item=1)\nexcept TypeError:\n    print(\"positional\", h)\nselfref = []\nheappush(selfref, selfref)\nprint(selfref[0] is selfref, heappop(selfref) is selfref, len(selfref))\nclass QuietList(list):\n    def append(self, x):\n        raise ValueError(\"append\")\n    def pop(self):\n        raise ValueError(\"pop\")\nspecial = QuietList([4, 3, 2])\nheapify(special)\nheappush(special, 1)\nprint(heappop(special), heappop(special), heappop(special), heappop(special))\n\nevents = []\nclass Node:\n    def __init__(self, n):\n        self.n = n\n    def __lt__(self, other):\n        events.append((self.n, other.n))\n        if mode == \"tie\":\n            return False\n        if mode == \"flip\":\n            return len(events) % 2 == 1\n        if mode == \"fail\" and len(events) == 2:\n            raise ValueError(\"second\")\n        if mode == \"reenter\" and len(events) == 1:\n            print(\"reentered\", heappop(q).n)\n        if mode == \"size-fail\":\n            q.append(Node(44))\n            raise ValueError(\"preserve\")\n        if mode == \"replace\" and len(events) == 1:\n            q[-1] = Node(55)\n        return self.n < other.n\n\ndef show():\n    result = []\n    for x in q:\n        result.append(x.n)\n    print(mode, result, events)\n\nfor mode in (\"tie\", \"flip\", \"fail\"):\n    events.clear()\n    q = [Node(4), Node(3), Node(2), Node(1), Node(0)]\n    try:\n        heapify(q)\n    except ValueError as e:\n        print(\"heapify\", str(e))\n    show()\nfor mode in (\"fail\", \"reenter\", \"size-fail\", \"replace\"):\n    events.clear()\n    q = [Node(1), Node(2), Node(3)]\n    try:\n        heappush(q, Node(0))\n    except ValueError as e:\n        print(\"push\", str(e))\n    except RuntimeError as e:\n        print(\"push\", str(e))\n    show()\nevents.clear()\nmode = \"fail\"\nq = [Node(1), Node(2), Node(3), Node(4), Node(5), Node(6)]\ntry:\n    heappop(q)\nexcept ValueError as e:\n    print(\"pop\", str(e))\nshow()\n\nclass Reverse:\n    def __gt__(self, other):\n        events.append(\"reflected\")\n        return True\nclass Left:\n    def __lt__(self, other):\n        events.append(\"left\")\n        return NotImplemented\nevents.clear()\nr = [Reverse()]\nleft = Left()\nheappush(r, left)\nprint(r[0] is left, events)\n","scheduler":"from heapq import heapify, heappush, heappop\n\nclass Job:\n    def __init__(self, name):\n        self.name = name\n    def __lt__(self, other):\n        raise ValueError(\"payload compared\")\n\ndef schedule():\n    queue = []\n    for tick, serial, job in [(8, 0, \"publish\"), (2, 1, \"load\"), (2, 2, \"check\"), (7, 3, \"flush\")]:\n        heappush(queue, (tick, serial, Job(job)))\n    history = []\n    while queue:\n        tick, serial, job = heappop(queue)\n        if job.name == \"load\":\n            heappush(queue, (tick + 2, 4, Job(\"retry\")))\n        history.append((tick, job.name))\n    return history\n\nprint(schedule())\nclass Stamp:\n    def __init__(self, key):\n        self.key = key\n    def __lt__(self, other):\n        trace[0] = trace[0] + 1\n        trace[1] = (trace[1] * 37 + self.key * 3001 + other.key) % 1000003\n        return self.key < other.key\nfor n in (2500, 2501):\n    trace = [0, 0]\n    heap = []\n    for i in range(n):\n        heap.append(Stamp(n-i))\n    heapify(heap)\n    print(n, heap[0].key, trace)\n","empty":"from heapq import heappop\nheappop([])\n","slots":"import heapq\nfrom heapq import heappush, heappop, heapify\nprint(heappush is heapq.heappush, heappop is heapq.heappop, heapify is heapq.heapify)\nh = [5, 3, 4, -1, 3, 9]\nalias = h\nprint(heapify(h), h, h is alias)\nprint(heappush(h, -2), alias)\nprint(heappop(h), alias)\nwhile h:\n    print(heappop(h), h)\ntry:\n    heappop(h)\nexcept IndexError as e:\n    print(str(e))\ntry:\n    heappush((), 3)\nexcept TypeError as e:\n    print(str(e))\ntry:\n    heapify(())\nexcept TypeError as e:\n    print(str(e))\ntry:\n    heappop(())\nexcept TypeError as e:\n    print(str(e))\ntry:\n    heappush(heap=h, item=1)\nexcept TypeError:\n    print(\"positional\", h)\nselfref = []\nheappush(selfref, selfref)\nprint(selfref[0] is selfref, heappop(selfref) is selfref, len(selfref))\nclass QuietList(list):\n    def append(self, x):\n        raise ValueError(\"append\")\n    def pop(self):\n        raise ValueError(\"pop\")\n    def __getitem__(self, key):\n        raise ValueError(\"get\")\n    def __setitem__(self, key, value):\n        raise ValueError(\"set\")\n    def __len__(self):\n        raise ValueError(\"len\")\nspecial = QuietList([4, 3, 2])\nheapify(special)\nheappush(special, 1)\nprint(heappop(special), heappop(special), heappop(special), heappop(special))\n\nevents = []\nclass Node:\n    def __init__(self, n):\n        self.n = n\n    def __lt__(self, other):\n        events.append((self.n, other.n))\n        if mode == \"tie\":\n            return False\n        if mode == \"flip\":\n            return len(events) % 2 == 1\n        if mode == \"fail\" and len(events) == 2:\n            raise ValueError(\"second\")\n        if mode == \"reenter\" and len(events) == 1:\n            print(\"reentered\", heappop(q).n)\n        if mode == \"size-fail\":\n            q.append(Node(44))\n            raise ValueError(\"preserve\")\n        if mode == \"replace\" and len(events) == 1:\n            q[-1] = Node(55)\n        return self.n < other.n\n\ndef show():\n    result = []\n    for x in q:\n        result.append(x.n)\n    print(mode, result, events)\n\nfor mode in (\"tie\", \"flip\", \"fail\"):\n    events.clear()\n    q = [Node(4), Node(3), Node(2), Node(1), Node(0)]\n    try:\n        heapify(q)\n    except ValueError as e:\n        print(\"heapify\", str(e))\n    show()\nfor mode in (\"fail\", \"reenter\", \"size-fail\", \"replace\"):\n    events.clear()\n    q = [Node(1), Node(2), Node(3)]\n    try:\n        heappush(q, Node(0))\n    except ValueError as e:\n        print(\"push\", str(e))\n    except RuntimeError as e:\n        print(\"push\", str(e))\n    show()\nevents.clear()\nmode = \"fail\"\nq = [Node(1), Node(2), Node(3), Node(4), Node(5), Node(6)]\ntry:\n    heappop(q)\nexcept ValueError as e:\n    print(\"pop\", str(e))\nshow()\n\nclass Reverse:\n    def __gt__(self, other):\n        events.append(\"reflected\")\n        return True\nclass Left:\n    def __lt__(self, other):\n        events.append(\"left\")\n        return NotImplemented\nevents.clear()\nr = [Reverse()]\nleft = Left()\nheappush(r, left)\nprint(r[0] is left, events)\n"}
EXPECTED={"entry":"True True True\nNone [-1, 3, 4, 3, 5, 9] True\nNone [-2, 3, -1, 3, 5, 9, 4]\n-2 [-1, 3, 4, 3, 5, 9]\n-1 [3, 3, 4, 9, 5]\n3 [3, 5, 4, 9]\n3 [4, 5, 9]\n4 [5, 9]\n5 [9]\n9 []\nindex out of range\nheappush() argument 1 must be list, not tuple\nheapify() argument must be list, not tuple\nheappop() argument must be list, not tuple\npositional []\nTrue True 0\n1 2 3 4\ntie [2, 0, 4, 1, 3] [(1, 0), (3, 0), (0, 2), (4, 2)]\nflip [1, 4, 2, 3, 0] [(1, 0), (3, 1), (1, 2), (3, 0), (4, 0), (4, 1)]\nheapify second\nfail [4, 0, 2, 1, 3] [(1, 0), (3, 0)]\npush second\nfail [1, 0, 3, 2] [(0, 2), (0, 1)]\nreentered 1\npush list changed size during iteration\nreenter [0, 2, 3] [(0, 2), (2, 3), (0, 2)]\npush preserve\nsize-fail [1, 2, 3, 0, 44] [(0, 2)]\nreplace [1, 55, 3, 2] [(0, 2), (55, 1)]\npop second\nfail [2, 6, 3, 4, 5] [(2, 3), (4, 5)]\nTrue ['left', 'reflected']\n","scheduler":"[(2, 'load'), (2, 'check'), (4, 'retry'), (7, 'flush'), (8, 'publish')]\n2500 1 [3738, 966080]\n2501 1 [3742, 53522]\n","empty":"","slots":"True True True\nNone [-1, 3, 4, 3, 5, 9] True\nNone [-2, 3, -1, 3, 5, 9, 4]\n-2 [-1, 3, 4, 3, 5, 9]\n-1 [3, 3, 4, 9, 5]\n3 [3, 5, 4, 9]\n3 [4, 5, 9]\n4 [5, 9]\n5 [9]\n9 []\nindex out of range\nheappush() argument 1 must be list, not tuple\nheapify() argument must be list, not tuple\nheappop() argument must be list, not tuple\npositional []\nTrue True 0\n1 2 3 4\ntie [2, 0, 4, 1, 3] [(1, 0), (3, 0), (0, 2), (4, 2)]\nflip [1, 4, 2, 3, 0] [(1, 0), (3, 1), (1, 2), (3, 0), (4, 0), (4, 1)]\nheapify second\nfail [4, 0, 2, 1, 3] [(1, 0), (3, 0)]\npush second\nfail [1, 0, 3, 2] [(0, 2), (0, 1)]\nreentered 1\npush list changed size during iteration\nreenter [0, 2, 3] [(0, 2), (2, 3), (0, 2)]\npush preserve\nsize-fail [1, 2, 3, 0, 44] [(0, 2)]\nreplace [1, 55, 3, 2] [(0, 2), (55, 1)]\npop second\nfail [2, 6, 3, 4, 5] [(2, 3), (4, 5)]\nTrue ['left', 'reflected']\n"}
SLOT_ERROR=b"NotImplementedError: list subclass slot __getitem__ is not supported"
assert hashlib.sha256(SOURCE["slots"].encode()).hexdigest()=="5d8d28b675aca7d287d4a7ec9d05f19e03584c99b8a67ea7b8206b2346a362e6"
assert SOURCE["slots"].splitlines()[33]=="class QuietList(list):"
assert SOURCE["entry"]==SOURCE["slots"][:SOURCE["slots"].index("    def __getitem__")]+SOURCE["slots"][SOURCE["slots"].index("special = QuietList"):]
GUARD="ModuleNotFoundError: No module named 'heapq'"
EMPTY=b"IndexError: index out of range"
LAYOUT=r'''// 最小堆的三个公开操作。用 list 的原始存储和统一富比较；回调前后不持有元素槽引用。
#if NATIVE_HEAP_OPS
using System;
using System.Collections.Generic;
using System.Numerics;

namespace RyuPy.Runtime;

internal static class PyHeapOps
{
    internal static Dictionary<string, object?> Attributes() => new(StringComparer.Ordinal)
    {
        ["heappush"] = PyNativeFunctions.Create("heappush", ["heap", "item"], [null, null], 2,
            a => Push(Require(a[0], "heappush", " 1"), a[1]), ["posonly", "posonly"]),
        ["heappop"] = PyNativeFunctions.Create("heappop", ["heap"], [null], 1,
            a => Pop(Require(a[0], "heappop", "")), ["posonly"]),
        ["heapify"] = PyNativeFunctions.Create("heapify", ["heap"], [null], 1,
            a => Arrange(Require(a[0], "heapify", "")), ["posonly"]),
    };

    private static PyList Require(object? value, string op, string arg)
    {
        if (PyListLayout.TryGet(value, out var list)) return list;
        throw (PyBaseException)PyErrors.PrepareRaise(new PyTypeError(
            $"{op}() argument{arg} must be list, not {PyRepr.TypeName(value)}"));
    }

    private static bool Less(PyList heap, int a, int b)
    {
        int length = heap.Count;
        bool result = PyOps.Compare(PyOps.Lt, heap.GetItem((long)a) ?? PyNone.Instance,
            heap.GetItem((long)b) ?? PyNone.Instance);
        // 比较或真值判断本已抛错时保留原错；等长替换时下面重新取槽。
        if (length != heap.Count)
            throw (PyBaseException)PyErrors.PrepareRaise(new PyRuntimeError("list changed size during iteration"));
        return result;
    }

    private static void Swap(PyList heap, int i, int j)
    {
        object? before = heap.GetItem((long)i);
        heap.SetItem((long)i, heap.GetItem((long)j));
        heap.SetItem((long)j, before);
    }

    private static void Rise(PyList heap, int index, int stop)
    {
        while (index > stop)
        {
            int parent = (index - 1) / 2;
            if (!Less(heap, index, parent)) return;
            Swap(heap, index, parent);
            index = parent;
        }
    }

    private static void Repair(PyList heap, int start)
    {
        int p = start;
        while (p < heap.Count / 2)
        {
            int left = p * 2 + 1;
            int next = left + 1 < heap.Count && !Less(heap, left, left + 1) ? left + 1 : left;
            Swap(heap, p, next);
            p = next;
        }
        Rise(heap, p, start);
    }

    private static object Push(PyList heap, object? value)
    {
        heap.Append(value);
        Rise(heap, heap.Count - 1, 0);
        return PyNone.Instance;
    }

    private static object? Pop(PyList heap)
    {
        if (heap.Count == 0)
            throw (PyBaseException)PyErrors.PrepareRaise(new PyIndexError("index out of range"));
        object? result = heap.GetItem(0L);
        object? tail = heap.GetItem(-1L);
        heap.DelItem(-1L);
        if (heap.Count != 0)
        {
            heap.SetItem(0L, tail);
            Repair(heap, 0);
        }
        return result;
    }

    private static object Arrange(PyList heap)
    {
        int parents = heap.Count / 2;
        if (heap.Count <= 2500)
        {
            for (int i = parents - 1; i >= 0; --i) Repair(heap, i);
        }
        else
        {
            // 大堆的访问顺序也会被 __lt__ 观察：按两层的父结点起点，完成左子树后紧接其父。
            int bottom = (1 << BitOperations.Log2((uint)parents + 1)) - 1;
            for (int i = bottom - 1; i >= parents / 2; --i) Visit(heap, i);
            for (int i = parents - 1; i >= bottom; --i) Visit(heap, i);
        }
        return PyNone.Instance;
    }

    private static void Visit(PyList heap, int p)
    {
        Repair(heap, p);
        while ((p & 1) != 0)
        {
            p /= 2;
            Repair(heap, p);
        }
    }
}
#endif
'''
def apply():
    # 仅在隔离的诊断工作树运行，默认编译不发布 heapq。
    from pathlib import Path
    root=Path.cwd()/'runtime/RyuPy.Runtime'
    def replace(name,before,after,n=1):
        path=root/(name+'.cs')
        s=path.read_text()
        if s.count(before)!=n: raise ValueError((name,before,s.count(before)))
        path.write_text(s.replace(before,after))
    def add(name,before,body,n=1):
        replace(name,before,'#if NATIVE_HEAP_OPS\n'+body+'\n#endif\n'+before,n)
    add('PyNativeModules','        PyModules.RegisterNative("bisect", PyBisect.CreateAttributes());',
        '        if (PyProvider.Current is null && Environment.GetEnvironmentVariable("RYUPY_TEST_HEAP_OPS") == "1")\n            PyModules.RegisterNative("heapq", PyHeapOps.Attributes());')
    def edit(file,anchor,extra):
        p=Path(file)
        data=p.read_text()
        assert data.count(anchor)==1
        p.write_text(data.replace(anchor,anchor+extra))
    edit("crates/ryupy-cli/Cargo.toml","[features]\n",'native-heap-ops = ["ryupy-driver/native-heap-ops"]\n')
    edit("crates/ryupy-driver/Cargo.toml","[features]\n",'native-heap-ops = []\n')
    edit("crates/ryupy-driver/runtime_bundle_build.rs",'        .arg("build")\n',
    "        .arg(if cfg!(feature = \"native-heap-ops\") {\n            \"-p:NativeHeapOps=true\"\n        } else {\n            \"-p:NativeHeapOps=false\"\n        })\n")
    edit(root/"RyuPy.Runtime.csproj",'<TargetFramework>net10.0</TargetFramework>\n',
    "    <DefineConstants Condition=\"'$(NativeHeapOps)' == 'true'\">$(DefineConstants);NATIVE_HEAP_OPS;CIL_ENTRY_PROBE</DefineConstants>\n")
    (root/"PyHeapOps.cs").write_text(LAYOUT)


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

def oracle():
    for name,source in SOURCE.items():
        folder=OUT/name
        folder.mkdir()
        (folder/"input.source").write_text(source)
        row={"source":digest(source.encode()),"oracle":digest(EXPECTED[name].encode())}
        report["source"][name]=row
        with tempfile.TemporaryDirectory() as w:
            script=Path(w)/"entry.py"
            script.write_text(source)
            for tag,python,version in [("cp12",sys.executable,"3.12.13"),("cp13",os.environ["CP13"],"3.13.5")]:
                assert subprocess.check_output([python,"-ISB","-c","import sys; print(sys.implementation.name, sys.version.split()[0])"],text=True).strip()=="cpython "+version
                report["tools"][tag]=sha(python)
                p=subprocess.run([python,"-ISB",script],cwd=w,capture_output=True,timeout=30)
                (folder/(tag+".stdout")).write_bytes(p.stdout)
                (folder/(tag+".stderr")).write_bytes(p.stderr)
                assert p.stdout==EXPECTED[name].encode()
                if name=="empty":
                    assert p.returncode==1 and p.stderr.splitlines()[-1]==EMPTY
                else:
                    assert p.returncode==0 and not p.stderr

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
    for key in ("ryupy_hir","ryupy_mir"):
        [flags]=[r["features"] for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]==key]
        report[key+"_features"]=flags
        assert not flags,flags
    [build]=[r for r in rows if r.get("reason")=="build-script-executed" and r["package_id"]==driver["package_id"]]
    out=Path(build["out_dir"]).resolve(strict=True)
    assert out.is_relative_to(target)
    payload=out/"runtime_payload.rs"
    shutil.copyfile(payload,OUT/payload.name)
    [runtime]=re.findall(r'\("RyuPy\.Runtime\.dll", include_bytes!\("([^"]+)"\)\),',payload.read_text())
    dll=Path(runtime)
    assert not dll.is_symlink() and dll.resolve(strict=True)==out/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    blob=dll.read_bytes()
    assert b"PyHeapOps\x00" in blob and b"CilEntryProbe\x00" in blob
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

def verify_calls(name,rows):
    from collections import Counter
    count=Counter(r["qualname"] for r in rows if r["kind"]=="function")
    if name=="entry":
        assert count["Node.__lt__"]==22 and count["Node.__init__"]==39 and count["show"]==8,count
        assert count["Reverse.__gt__"]==count["Left.__lt__"]==1,count
        assert not any(k and k.startswith("QuietList.") for k in count),count
    else:
        assert count["Stamp.__lt__"]==7480 and count["Stamp.__init__"]==5001,count
        assert count["schedule"]==1 and count["Job.__init__"]==5 and not count["Job.__lt__"],count
    return dict(count)

def childrun(name,mode,folder,work,exe,row):
    watch=folder/"on.jsonl"
    clean={"HOME":str(work),"TMPDIR":str(work),"PATH":"","LC_ALL":"C.UTF-8",
           "PYTHONHOME":"/absent","PYTHONPATH":"/absent"}
    if mode=="jit":
        clean["DOTNET_ROOT"]=os.environ["DOTNET_ROOT"]
    if name=="entry":
        off=run_process([exe],work,clean,folder/"off",90,folder,check=False)
        out,err=streams(folder,"off")
        assert not off["failure"] and off["exit"]==1 and not out and GUARD.encode() in err
        row["same_image_off"]="heapq absent"
    active={**clean,FLAG:"1"}
    proc=run_process([exe],work,{**active,WATCH:str(watch)},folder/"on",90,folder,check=False)
    out,err=streams(folder,"on")
    row.update(exit=proc["exit"],stdout=digest(out),stderr=digest(err),diagnostic=err.decode(errors="replace")[:1600])
    save()
    assert not proc["failure"] and sha(exe)==row["image"]
    rows=entries(watch)
    if name=="slots":
        assert proc["exit"]==1 and out==b"".join(EXPECTED[name].encode().splitlines(keepends=True)[:16])
        assert err.splitlines()[-1]==SLOT_ERROR and b'File "entry.py", line 34, in <module>' in err,err
        assert not any(r["kind"]=="function" for r in rows)
    elif name=="empty":
        assert proc["exit"]==1 and not out and err.splitlines()[-1]==EMPTY,err
        assert not any(r["kind"]=="function" for r in rows)
    else:
        assert proc["exit"]==0 and not err and out==EXPECTED[name].encode(),(out,err)
        row["function_entries"]=verify_calls(name,rows)
    row["unknown_entries"]=sum(r["kind"]=="unknown" for r in rows)
    loaded=run_process([exe],work,{**active,"LD_DEBUG":"libs,files","LD_DEBUG_OUTPUT":str(work/"loader")},folder/"loaded",90,folder,check=False)
    raw=b"".join(p.read_bytes() for p in work.glob("loader.*"))
    (folder/"loader.log").write_bytes(raw)
    assert not loaded["failure"] and loaded["exit"]==proc["exit"] and streams(folder,"loaded")== (out,err)
    assert b"transferring control:" in raw and b"libc.so" in raw
    assert all(x not in raw.lower() for x in (b"libpython",b"ryupy.cpython",b"cpython-provider"))
    assert sha(exe)==row["image"]
    row["status"]={"slots":"explicit-list-layout-refusal","empty":"matched-IndexError"}.get(name,"matched")

def measure(name,mode):
    folder=OUT/name/mode
    folder.mkdir()
    row=report["runs"][name+"-"+mode]={"status":"preparing"}
    with tempfile.TemporaryDirectory(prefix="移动 HeapOps ") as moved:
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
    report["stage"]="dual-cpython"
    save()
    oracle()
    report["stage"]="scratch overlay"
    save()
    apply()
    check_source(AFTER)
    report["overlay_sha256"]=AFTER
    (OUT/"overlay.diff").write_bytes(subprocess.check_output(["git","diff","--no-ext-diff"]))
    (OUT/"PyHeapOps.cs").write_text(LAYOUT)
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
    for name in SOURCE: measure(name,"onefile")
    check_source(AFTER)
    report.update(stage="done",status="bounded-entry-with-slot-refusal")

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
    report=dict(base=REV,status="pending",stage="initial",tools={},source={},runs={},full_heapq=False,networkx=False)
    try:
        run()
    except Exception:
        report.update(status="failed",error=traceback.format_exc()[-1800:])
        raise
    finally:
        save()
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as md:
            print("### Native heap operations:",report["stage"],report["status"],file=md)
            print("Original standalone entry (slots) rejected as before. Unsupported list slots are NOT a positive.",file=md)
            print("Base:",REV,"; trial overlay only. No provider, full heapq, queue or project result.",file=md)
            for k,v in report["runs"].items(): print("*",k,v.get("status"),file=md)
