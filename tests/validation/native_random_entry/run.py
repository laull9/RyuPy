"""隔离的 Random 单链实验。只消费实际 Python 输入和内嵌 Runtime，不参与产品发布。"""
import ast, hashlib, json, os, re, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path
from types import SimpleNamespace

REV="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
FEATURE="native-random-layout"
FLAG="RYUPY_TEST_RANDOM_LAYOUT"
WATCH="RYUPY_TEST_CIL_ENTRIES"
BEFORE,AFTER=[{"runtime/RyuPy.Runtime/PyClasses.cs":"519129095e0d9498b15d28bff7892c91099ebe9698f9b12c758afe2050b03a91","runtime/RyuPy.Runtime/PyRuntimeBases.cs":"845afc4ac9c1077a590b13395b74da865d4050d76f7ec449b6bc56e6b467687c","runtime/RyuPy.Runtime/PyClassOps.cs":"a5b06edf09e7568407e6bf64779fe5c7359e77cb5da10b1cea82d8f0a1499c2d","runtime/RyuPy.Runtime/PyClassMro.cs":"9ee92e6616a7765b1b18b36e8ecae8131f14ea749419558f623aed1e2d5425e4","runtime/RyuPy.Runtime/PyOrdinaryClassFinalize.cs":"1e5085860b8286af6b4e8a7b36c3d82031f50c92b8cd572853e972c009b74837","runtime/RyuPy.Runtime/PyRandom.cs":"2be2b88748433aef13574a27cc6d3fcedd89701aac91d11c632867f8e3e0a1f0","runtime/RyuPy.Runtime/PyRandomState.cs":"0f341a2126b383aa1e7c1579e6763a9779e68f4f28246dc353b67dae55241074","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"886c5afb7490c9d422a105c13165747f01a9253260064d7b9b490bd379430b18","crates/ryupy-cli/Cargo.toml":"647fe7beeabe97f6a9389943b4ff6959b16890d75d725da116585ff4d36e105f","crates/ryupy-driver/Cargo.toml":"be78a0ed8d720d38f83c055352904447c8f24be000ea4216f945af42be5d6074","crates/ryupy-driver/runtime_bundle_build.rs":"c40cb749f3dbb9af95be17bd66e65acdfb7a3e929f8cb10e5c78202334ddf126"},{"runtime/RyuPy.Runtime/PyClasses.cs":"d6f86a4a14a5bae279620c4d78e89ed85d2c1427805e44105794739c83d263f6","runtime/RyuPy.Runtime/PyRuntimeBases.cs":"0b36a8ec7c1910f2d1b2a4194a3cd322fcaadbfacdc8ae5460d411358684c3bf","runtime/RyuPy.Runtime/PyClassOps.cs":"ddd0a46483853b68ed772b0f760995b36ef01fb76123ae21472c460d23b516b7","runtime/RyuPy.Runtime/PyClassMro.cs":"c12b034ac77eb490aead1809f026880896f5260b3c50475ef64e772aa06af309","runtime/RyuPy.Runtime/PyOrdinaryClassFinalize.cs":"bc66f32433b8f4a51f5b8e0c695c2cf624eb35739b560d96b016381fed194a6b","runtime/RyuPy.Runtime/PyRandom.cs":"e265e116dc98a4887577ec238ee87fb15e66b0782fdbd263dbeb227b16b1859a","runtime/RyuPy.Runtime/PyRandomState.cs":"7f036abf8d8c7e0c7b8f776fd80ecbe982eaa60d0dce1f109b7c8f10fdafbbf0","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"4cb39432753c93bb95c833ff20934c0bf2f83c057cdc8724be5ea3a040e02116","crates/ryupy-cli/Cargo.toml":"ff7c70a93001fdb82cbd9e3178c84dae422f4a0ced943590ccbc834b0f02d6c2","crates/ryupy-driver/Cargo.toml":"5fb29d72b089dc84a05ab6d353a23136729eb0e91dc79cdfd71a19f89fcfa101","crates/ryupy-driver/runtime_bundle_build.rs":"76abcb71afafd8e0848f28ed07f9c1649773c59ded693dd5bb1a9d10adf2f2c8","runtime/RyuPy.Runtime/PyRandomLayout.cs":"efa9db18500968a4719d4fb8d887218d9f3d9690f2a2616a38034a65db8b05cc"}]
SOURCE={"entry":"import random\nfrom random import Random as R\nevents = []\nclass Plain(random.Random):\n    pass\ncore = R.__base__\nclass F(R):\n    def random(self):\n        events.append('f')\n        return 0.25\nclass B(R):\n    def getrandbits(self, k):\n        events.append(k)\n        return 1\nclass Both(R):\n    def random(self):\n        raise RuntimeError('wrong float route')\n    def getrandbits(self, k):\n        events.append(k)\n        return 1\nclass Custom(Both):\n    def _randbelow(self, n):\n        events.append(-n)\n        return 2\nclass F2(F):\n    pass\nclass NewB(F):\n    def getrandbits(self, k):\n        events.append(k)\n        return 1\nclass NewF(B):\n    def random(self):\n        events.append('f')\n        return 0.25\nprint(R is random.Random, R is not core, R.__module__, core.__module__, R.__mro__ == (R, core, object))\nprint(R.__bases__ is R.__bases__, F.__mro__ is F.__mro__, F.__base__ is R, F2.__mro__ == (F2, F, R, core, object))\nprint(len({R: 1, core: 2, F: 3}), hash(F)==hash(F), hash(R)==hash(R))\nfor cls in [Plain, F, B, Both, Custom, F2, NewB, NewF]:\n    events.clear()\n    r = cls(17)\n    print(cls.__name__, type(r) is cls, isinstance(r, R), isinstance(r, core), issubclass(cls, R), hash(r)==hash(r))\n    print('_randbelow' in cls.__dict__, cls._randbelow is R._randbelow_with_getrandbits, cls._randbelow is R._randbelow_without_getrandbits)\n    print(r.randrange(4), r.choice('abc'), events)\nclass Seed(R):\n    def seed(self, value=None, version=2):\n        events.append(value)\n        super().seed(value, version)\nevents.clear()\na = Seed(12)\nb = Seed(12)\ns = a.getstate()\nprint(events, s[0], len(s[1]), s[2], s == b.getstate(), s is not b.getstate(), s[1] is not b.getstate()[1])\none = a.random()\ntwo = a.getrandbits(35)\nprint(two, s != a.getstate(), s == b.getstate())\na.setstate(s)\nprint(one == a.random(), two == a.getrandbits(35))\na.gauss_next = 7\na.seed(12)\nprint(a.gauss_next is None, a.getstate()==s, events)\nclass External(R):\n    def seed(self, v):\n        self.current = v\n    def getstate(self):\n        return self.current\n    def setstate(self, v):\n        self.current = v\ntoken = []\nx = External(token)\nprint(x.getstate() is token, x.random()==0.0)\nx.setstate(s)\nprint(x.getstate() is s)\nclass Once(R):\n    def getrandbits(self, k):\n        events.append(k)\n        self.getrandbits = replacement\n        if len(events)==1:\n            return 4\n        return 3\ndef replacement(k):\n    return 0\nevents.clear()\no = Once(17)\nprint(o.randrange(4), o.randrange(4), events)\n","hook":"import random\nclass Hooks(random.Random):\n    def __init_subclass__(cls):\n        print('user-hook')\nclass Child(Hooks):\n    pass\nprint('published')\n","mi":"import random\nclass Other:\n    pass\nclass Mixed(random.Random, Other):\n    pass\nprint('published')\n","v2":"import random\nclass Plain(random.Random):\n    pass\nr = Plain(12)\ns = r.getstate()\nr.setstate((2, s[1], s[2]))\nprint(r.getstate() == s)\n"}
EXPECTED={"entry":"True True random _random True\nTrue True True True\n3 True True\nPlain True True True True True\nFalse True False\n3 b []\nF True True True True True\nTrue False True\n0 c ['f', 'f']\nB True True True True True\nTrue True False\n1 b [3, 2]\nBoth True True True True True\nTrue True False\n1 b [3, 2]\nCustom True True True True True\nTrue False False\n2 c [-4, -3]\nF2 True True True True True\nFalse False True\n0 c ['f', 'f']\nNewB True True True True True\nTrue True False\n1 b [3, 2]\nNewF True True True True True\nTrue False True\n0 c ['f', 'f']\n[12, 12] 3 625 None True True True\n20003692076 True True\nTrue True\nTrue True [12, 12, 12]\nTrue True\nTrue\n3 0 [3, 3]\n","hook":"user-hook\npublished\n","mi":"published\n","v2":"True\n"}
GUARD="NotImplementedError: runtime bases currently require an ordinary user class"
REFUSE={"hook":"native Random does not support user __init_subclass__",
        "mi":"native Random does not support multiple inheritance",
        "v2":"native Random requires a complete version-3 tuple state"}
LAYOUT=r'''// 隔离实验：原生 Random 两层真实 PyClass 和单链派生，不借 Python 或反射执行。
#if NATIVE_RANDOM_LAYOUT
using System;
using System.Collections.Generic;
using System.Numerics;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    internal bool RandomLayout;
    internal bool RandomPublished;
    private PyTuple? _randomBases;
    internal PyTuple RandomBases() => _randomBases ??= new PyTuple([(object?)BaseClass ?? PyBaseObject.Type]);
    private PyTuple? _randomMro;
    internal PyTuple RandomMro() => _randomMro ??= new PyTuple(FullOrdinaryMro().ToArray());

    // 单根派生仅从已完成的实际随机类开始。不可直接继承 _random.Random。
    internal PyClass CheckRandomBase()
    {
        if (!RandomPublished || !RandomLayout || PyProvider.Current is not null
            || !IsSubclassOf(PyRandom.Root) || HasMultipleInheritance || DataclassActive
            || HasForeignHierarchy || HasSlotLayout || HasEnumMetadata || ExceptionFactory is not null)
            throw PyRandom.UnsupportedLayout();
        return this;
    }

    internal void FinalizeRandom()
    {
        if (RandomPublished || BaseClass is null || !IsNativeRuntimeClass || HasMultipleInheritance
            || HasForeignHierarchy || DataclassActive || HasSlotLayout || HasEnumMetadata || ExceptionFactory is not null)
            throw PyRandom.UnsupportedLayout();
        BaseClass.CheckRandomBase();
        foreach (var (name, value) in Attributes)
        {
            if (name == "__init_subclass__")
                throw new PyNotImplementedError("native Random does not support user __init_subclass__");
            if (name is "__module__" or "__qualname__" or "__doc__") continue;
            if ((name.StartsWith("__", StringComparison.Ordinal) && name.EndsWith("__", StringComparison.Ordinal)
                && name != "__init__") || value is not PyFunction)
                throw PyRandom.UnsupportedLayout();
        }
        // 本切拒绝用户 __init_subclass__、描述符和多继承。自身优先级不可跨层重排。
        foreach (var current in MroClasses())
        {
            var own = current.Attributes;
            if (own.ContainsKey("_randbelow")) break;
            bool bits = own.ContainsKey("getrandbits");
            if (!bits && !own.ContainsKey("random")) continue;
            string method = bits ? "_randbelow_with_getrandbits" : "_randbelow_without_getrandbits";
            if (!TryLookup(method, out _, out var selected) || selected is not PyFunction)
                throw PyRandom.UnsupportedLayout();
            SetAttr("_randbelow", selected);
            break;
        }
        RandomPublished = true;
    }

    internal PyInstance InvokeRandom(object?[] args, string[] names, object?[] values)
    {
        CheckRandomBase();
        if (!TryLookup("__init__", out var owner, out var init)) throw PyRandom.UnsupportedLayout();
        var instance = new PyInstance(this);
        PyRandom.Attach(instance);
        object? result = PyObject.InvokeBound(init, owner, instance, args, names, values);
        if (result is not null and not PyNone)
            throw new PyTypeError($"__init__() should return None, not '{PyRepr.TypeName(result)}'");
        return instance;
    }
}

internal sealed partial class PyRandomState
{
    internal void Zero() => _position = 0;
    internal PyTuple Snapshot()
    {
        var words = new object?[625];
        for (int i = 0; i < 624; i++) words[i] = PyInt.Box((long)_state[i]);
        words[624] = PyInt.Box(_position);
        return new PyTuple(words);
    }

    // 只在完整验证后改写 MT 状态。gauss_next 由上层按 Python 顺序独立写入。
    internal void Restore(PyTuple state)
    {
        if (state.Items.Length != 625) throw new PyValueError("state vector is the wrong size");
        var words = new uint[624];
        for (int i = 0; i <= 624; i++)
        {
            if (!PyInt.IsInt(state.Items[i])) throw PyRandom.UnsupportedLayout();
            BigInteger x = PyInt.ToBigInteger(state.Items[i]!);
            if (i == 624)
            {
                if (x.Sign < 0 || x > 624) throw new PyValueError("invalid state");
                words.CopyTo(_state, 0);
                _position = (int)x;
            }
            else if (x.Sign < 0) throw new PyOverflowError("can't convert negative value to unsigned int");
            else if (x > uint.MaxValue) throw PyRandom.UnsupportedLayout();
            else words[i] = (uint)x;
        }
    }
}

public sealed partial class PyRandom
{
    // 只在诊断进程启动时读取，默认仍由原先的 PyNativeType 提供接口。
    internal static readonly bool EnableLayout = Environment.GetEnvironmentVariable("RYUPY_TEST_RANDOM_LAYOUT") == "1";
    internal static PyClass Root { get; private set; } = null!;
    private static readonly ConditionalWeakTable<PyInstance, PyRandom> States = new();
    private PyRandom() => _state.Zero();
    internal static void Attach(PyInstance self) => States.Add(self, new PyRandom());
    internal static PyNotImplementedError UnsupportedLayout() =>
        new("unsupported native Random layout or protocol");
    private static PyRandom Data(object? self) =>
        self is PyInstance p && States.TryGetValue(p, out var rng) ? rng : throw UnsupportedLayout();

    private static object? Call(object? target, params object?[] args) =>
        PyOps.CallValue(target, args, [], []);
    private static object? Method(object? self, string key, params object?[] args) =>
        Call(PyObject.GetAttr(self, key), args);

    internal static Dictionary<string, object?> NewExports()
    {
        if (PyProvider.Current is not null) throw UnsupportedLayout();
        var core = new PyClass("Random") { IsNativeRuntimeClass = true, NativeDefinitionModule = "_random",
            RandomLayout = true, RandomPublished = true };
        Root = new PyClass("Random") { IsNativeRuntimeClass = true, NativeDefinitionModule = "random",
            RandomLayout = true, RandomPublished = true, BaseClass = core };
        var low = core.Attributes;
        var f = Root.Attributes;
        low["random"] = PyNativeFunctions.Create("random", ["self"], [null], 1, a => Data(a[0])._state.Random());
        low["getrandbits"] = PyNativeFunctions.Create("getrandbits", ["self","k"], [null,null], 2,
            a => Integer(Data(a[0])._state.Bits(BitCount(a[1]))), ["posonly","posonly"]);
        f["VERSION"] = 3L;
        f["__init__"] = PyNativeFunctions.Create("__init__", ["self","x"], [null,PyNone.Instance], 1,
            a => { Method(a[0],"seed",a[1]); PyObject.SetAttr(a[0],"gauss_next",PyNone.Instance); return null; });
        f["seed"] = PyNativeFunctions.Create("seed", ["self","a","version"], [null,PyNone.Instance,2L], 1,
            a => { Data(a[0]).Seed(a[1],a[2]); PyObject.SetAttr(a[0],"gauss_next",PyNone.Instance); return null; });
        f["getstate"] = PyNativeFunctions.Create("getstate", ["self"], [null], 1,
            a => new PyTuple([3L, Data(a[0])._state.Snapshot(), PyObject.GetAttr(a[0],"gauss_next")]));
        f["setstate"] = PyNativeFunctions.Create("setstate", ["self","state"], [null,null], 2,
            a => {
                if (a[1] is not PyTuple { Items: [var version,PyTuple words,var extra] }
                    || !PyInt.IsInt(version) || PyInt.ToBigInteger(version!) != 3)
                    throw new PyNotImplementedError("native Random requires a complete version-3 tuple state");
                PyObject.SetAttr(a[0],"gauss_next",extra);
                Data(a[0])._state.Restore(words);
                return null;
            });
        f["_randbelow"] = f["_randbelow_with_getrandbits"] = PyNativeFunctions.Create("_randbelow_with_getrandbits",
            ["self","n"], [null,null], 2, a => DrawBits(a[0],Index(a[1])));
        f["_randbelow_without_getrandbits"] = PyNativeFunctions.Create("_randbelow_without_getrandbits",
            ["self","n"], [null,null], 2, a => DrawFloat(a[0],Index(a[1])));
        f["randrange"] = PyNativeFunctions.Create("randrange", ["self","start","stop","step"],
            [null,null,PyNone.Instance,1L], 2, a => FromRange(a[0],a[1],a[2],a[3]));
        f["randint"] = PyNativeFunctions.Create("randint", ["self","a","b"], [null,null,null], 3,
            a => Method(a[0],"randrange",a[1],PyOps.Binary(PyOps.Add,a[2]!,1L)));
        f["choice"] = PyNativeFunctions.Create("choice", ["self","seq"], [null,null], 2,
            a => {
                if (Length(a[1]) == 0) throw new PyIndexError("Cannot choose from an empty sequence");
                return PyOps.GetItem(a[1], Method(a[0],"_randbelow",Length(a[1])));
            });
        f["shuffle"] = PyNativeFunctions.Create("shuffle", ["self","x"], [null,null], 2,
            a => {
                var draw = PyObject.GetAttr(a[0],"_randbelow");
                for (long i = Length(a[1])-1; i > 0; i--)
                {
                    var j = Call(draw,i+1);
                    var left = PyOps.GetItem(a[1],j);
                    var right = PyOps.GetItem(a[1],i);
                    PyOps.SetItem(a[1],i,left);
                    PyOps.SetItem(a[1],j,right);
                }
                return null;
            });
        f["gauss"] = Unsupported("gauss");
        var singleton = Root.Invoke([],[],[]);
        var exports = new Dictionary<string,object?>(StringComparer.Ordinal) { ["Random"]=Root, ["_inst"]=singleton };
        foreach (string name in new[] { "seed","random","getrandbits","randrange","randint","choice","shuffle","getstate","setstate","gauss" })
            exports[name] = PyObject.GetAttr(singleton,name);
        return exports;
    }

    private static object DrawBits(object? self, BigInteger n)
    {
        if (n.Sign <= 0 || n.GetBitLength() > PyInt.MaxBitShift) throw UnsupportedLayout();
        var draw = PyObject.GetAttr(self,"getrandbits");
        BigInteger r;
        do { r = Index(Call(draw,n.GetBitLength())); } while (r >= n);
        return Integer(r);
    }

    private static object DrawFloat(object? self, BigInteger n)
    {
        const long m = 1L << 53;
        if (n.Sign <= 0 || n >= m) throw UnsupportedLayout();
        var draw = PyObject.GetAttr(self,"random");
        double limit = (double)(m - m % (long)n) / m;
        while (true)
        {
            if (Call(draw) is not double r || !(r >= 0 && r < 1)) throw UnsupportedLayout();
            if (r < limit) return PyInt.Box((long)(r*m) % (long)n);
        }
    }

    private static object? FromRange(object? self, object? start, object? stop, object? step)
    {
        BigInteger first = Index(start);
        if (stop is null or PyNone)
        {
            if (step is not long unit || unit != 1) throw new PyTypeError("Missing a non-None stop argument");
            if (first <= 0) throw new PyValueError("empty range for randrange()");
            return Method(self,"_randbelow",Integer(first));
        }
        BigInteger end = Index(stop);
        BigInteger stride = Index(step);
        BigInteger width = end-first;
        if (stride.IsZero) throw new PyValueError("zero step for randrange()");
        if (width.Sign != stride.Sign)
        {
            if (stride == 1) throw new PyValueError($"empty range in randrange({first}, {end})");
            throw new PyValueError("empty range for randrange()");
        }
        BigInteger n = (BigInteger.Abs(width)-1)/BigInteger.Abs(stride)+1;
        return Integer(first + stride*Index(Method(self,"_randbelow",Integer(n))));
    }
}
#endif
'''
def apply():
    # 仅在隔离的诊断工作树运行，默认编译不启用 Random layout。
    from pathlib import Path
    root=Path.cwd()/'runtime/RyuPy.Runtime'
    def replace(name,before,after,n=1):
        path=root/(name+'.cs')
        s=path.read_text()
        if s.count(before)!=n: raise ValueError((name,before,s.count(before)))
        path.write_text(s.replace(before,after))
    def add(name,before,body,n=1):
        replace(name,before,'#if NATIVE_RANDOM_LAYOUT\n'+body+'\n#endif\n'+before,n)
    add('PyRuntimeBases','        if (value is not PyClass cls)',
        '        if (value is PyClass { RandomLayout: true } random) return random.CheckRandomBase();')
    add('PyClassOps','                case PyClass baseClass:',
        "                case PyClass { RandomLayout: true } parentRandom:\n                    if (factory is not null) throw PyRandom.UnsupportedLayout();\n                    cls.BaseClass = parentRandom.CheckRandomBase();\n                    cls.RandomLayout = cls.IsNativeRuntimeClass = true;\n                    break;")
    add('PyOrdinaryClassFinalize','        if (HasStringLayout) { FinalizeStringConstruction(); return; }',
        '        if (RandomLayout) { FinalizeRandom(); return; }')
    add('PyClassMro','        if (!HasOrdinaryLexicalLayout && !HasDictC3Layout)',
        '        if (RandomLayout) return RandomMro();')
    add('PyClasses','        GuardNativeProtocolMutation(name);',
        '        if (RandomLayout && RandomPublished) throw PyRandom.UnsupportedLayout();',2)
    add('PyClasses','        if (HasStringLayout) return PyStringLayout.Construct(this, args, kwNames, kwValues);',
        '        if (RandomLayout) return InvokeRandom(args, kwNames, kwValues);')
    add('PyRandom','        var defaults = new PyRandom(PyNone.Instance);',
        '        if (PyRandom.EnableLayout) return PyRandom.NewExports();')
    replace('PyRandom','public sealed class PyRandom :','public sealed partial class PyRandom :')
    replace('PyRandomState','internal sealed class PyRandomState','internal sealed partial class PyRandomState')
    add('PyClassMro','        : _miBasesTuple is { } bases ? bases',
        '        : RandomLayout ? RandomBases()')
    add('PyClassMro','        if (ForeignCandidate(bases))\n        {\n            foreach (object? value in bases)',
        "        if (Array.Exists(bases, static value => value is PyClass { RandomLayout: true }))\n            throw new PyNotImplementedError(\"native Random does not support multiple inheritance\");")
    def edit(file,anchor,extra):
        p=Path(file)
        data=p.read_text()
        assert data.count(anchor)==1
        p.write_text(data.replace(anchor,anchor+extra))
    edit("crates/ryupy-cli/Cargo.toml","[features]\n",'native-random-layout = ["ryupy-driver/native-random-layout"]\n')
    edit("crates/ryupy-driver/Cargo.toml","[features]\n",'native-random-layout = []\n')
    edit("crates/ryupy-driver/runtime_bundle_build.rs",'        .arg("build")\n',
    "        .arg(if cfg!(feature = \"native-random-layout\") {\n            \"-p:NativeRandomLayout=true\"\n        } else {\n            \"-p:NativeRandomLayout=false\"\n        })\n")
    edit(root/"RyuPy.Runtime.csproj",'<TargetFramework>net10.0</TargetFramework>\n',
    "    <DefineConstants Condition=\"'$(NativeRandomLayout)' == 'true'\">$(DefineConstants);NATIVE_RANDOM_LAYOUT;CIL_ENTRY_PROBE</DefineConstants>\n")
    (root/"PyRandomLayout.cs").write_text(LAYOUT)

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
                assert p.returncode==0 and not p.stderr and p.stdout==EXPECTED[name].encode()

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
    assert b"FinalizeRandom\x00" in blob and b"CilEntryProbe\x00" in blob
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

def verify_calls(rows):
    from collections import Counter
    count=Counter(r["qualname"] for r in rows if r["kind"]=="function")
    required={"F.random":4,"B.getrandbits":2,"Both.getrandbits":2,"Custom._randbelow":2,
              "NewB.getrandbits":2,"NewF.random":2,"Seed.seed":3,
              "External.seed":1,"External.getstate":2,"External.setstate":1,
              "Once.getrandbits":2,"replacement":1}
    assert all(count[k]==v for k,v in required.items()) and not count["Both.random"],count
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
        row["same_image_off"]="ordinary base rejected"
    active={**clean,FLAG:"1"}
    proc=run_process([exe],work,{**active,WATCH:str(watch)},folder/"on",90,folder,check=False)
    out,err=streams(folder,"on")
    row.update(exit=proc["exit"],stdout=digest(out),stderr=digest(err),diagnostic=err.decode(errors="replace")[:1600])
    save()
    assert not proc["failure"] and sha(exe)==row["image"]
    rows=entries(watch)
    if name!="entry":
        assert proc["exit"]==1 and not out and ("NotImplementedError: "+REFUSE[name]).encode() in err,err
        row["status"]="explicit runtime rejection"
        return
    assert proc["exit"]==0 and not err and out==EXPECTED[name].encode(),(out,err)
    row["function_entries"]=verify_calls(rows)
    row["unknown_entries"]=sum(r["kind"]=="unknown" for r in rows)
    loaded=run_process([exe],work,{**active,"LD_DEBUG":"libs,files","LD_DEBUG_OUTPUT":str(work/"loader")},folder/"loaded",90,folder,check=False)
    raw=b"".join(p.read_bytes() for p in work.glob("loader.*"))
    (folder/"loader.log").write_bytes(raw)
    assert not loaded["failure"] and loaded["exit"]==0 and streams(folder,"loaded")== (out,err)
    assert b"transferring control:" in raw and b"libc.so" in raw
    assert all(x not in raw.lower() for x in (b"libpython",b"ryupy.cpython",b"cpython-provider"))
    assert sha(exe)==row["image"]
    row["status"]="matched"

def measure(name,mode):
    folder=OUT/name/mode
    folder.mkdir()
    row=report["runs"][name+"-"+mode]={"status":"preparing"}
    with tempfile.TemporaryDirectory(prefix="移动 Random ") as moved:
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
    (OUT/"PyRandomLayout.cs").write_text(LAYOUT)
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
    report=dict(base=REV,status="pending",stage="initial",tools={},source={},runs={},full_random=False,networkx=False)
    try:
        run()
    except Exception:
        report.update(status="failed",error=traceback.format_exc()[-1800:])
        raise
    finally:
        save()
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as md:
            print("### Random native layout:",report["stage"],report["status"],file=md)
            print("Base:",REV,"; trial overlay only. No full Random, NumPy or project result.",file=md)
            for k,v in report["runs"].items(): print("*",k,v.get("status"),file=md)
