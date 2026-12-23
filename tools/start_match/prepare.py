"""固定上轮 B；只在独立源码树中为 match 选择起点执行器，不改变默认产品。"""
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import sys
import xml.etree.ElementTree as ET

if not __debug__:
    raise SystemExit("必须启用断言")

HERE = Path(__file__).resolve().parent
LOCK = HERE.parent / "binder_scratch"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(LOCK / "prepare.py") == "c091ee7be018ecf4bbae7e4b1c197030d847c254cb226faa3789e5776a7d3647"
prior = runpy.run_path(str(LOCK / "prepare.py"))
WORK, OUT, tree, once = (prior[k] for k in ("WORK", "OUT", "tree", "once"))
LEFT, RIGHT = WORK / "reference", WORK / "point"
SCRIPT = WORK / "anchored/run.py"
TEST = "runtime/RyuPy.Runtime.Tests/PyRegexStartMatchTests.cs"
CHECK = "d7bf79b08192194568ca6b01fd1c8f58c7d98b5533822b4920cc44965f79f931"
BULK = "455ac0bda49d556af0d0017ce4e49a1fc1a7626e3bc67db3ef661c979bf8aed2"
RECEIPT = OUT / "start-match-inputs.json"
FILES = {
    "PyRegexPattern": [
        "0de0edd09333a49b033b8e23c842d7fb941bb68ff2ec0edc77342a7168e83d14",
        "6d81585c840a4e3be9868d440d7b8898a8107f31672ad79dba956b41d1a62598",
    ],
    "PyRegexBytes": [
        "768da8026b3f730dcb7d8cf0198b891b23e395a19c14fb7fc43c739380db6a08",
        "9620d995f185a5153f42e5cbd8f34a46cd1328be4b74935005c0c70d9b3d431d",
    ],
    "PyRegexMutableBytes": [
        "0766bf01838cf55ba24856da75988c3ab1bd02c37701e66c6af5ec7cc72fc840",
        "50fcec572f7072005a292140558baee56ac94d6cca7ae8840eadce9f767e6630",
    ],
}


def change(name, s):
    if name == 'PyRegexPattern':
        s = once(s, "// 仅在需要全匹配或空匹配重试时构造辅助执行器，避免每次compile无条件解析三份。","// 仅在实际使用 match、fullmatch 或空匹配重试时构造对应的辅助执行器。")
        s = once(s, '_full = new Lazy<Regex>(() => new Regex(', '_full = new AnchoredPlans(() => new Regex(')
        s = once(s, '    internal object? Apply(string method, object source, int start, int end)', r'''    // 全匹配和起点匹配共用一个惰性持有者；不改变普通搜索器、Scanner 或公开 Match。
    // 新增一个私有引用槽；只在首次 match 时编译并发布起点执行器。
    private sealed class AnchoredPlans(Func<Regex> full) : Lazy<Regex>(full)
    {
        private Regex? _atStart;

        internal Regex AtStart(Regex search)
        {
            Regex? current = System.Threading.Volatile.Read(ref _atStart);
            if (current is not null) return current;
            // \G 限制本次 Match 的起点。保留完整前缀供 lookbehind、^、\A 和边界断言读取。
            var created = new Regex("\\G(?:" + search.ToString() + ")", search.Options, search.MatchTimeout);
            return System.Threading.Interlocked.CompareExchange(ref _atStart, created, null) ?? created;
        }
    }

    private Regex SingleExecutor(string method) => method switch
    {
        "fullmatch" => _full.Value,
        "match" when _full is AnchoredPlans plans => plans.AtStart(_search),
        _ => _search,
    };

    internal object? Apply(string method, object source, int start, int end)''')
    return once(s, 'method == "fullmatch" ? _full.Value : _search','SingleExecutor(method)')


def runner():
    # 只新增一次双 CP 与四 Runtime 的同 PE 资格控制；原计时预算、配对顺序和漂移拒绝均不变。
    s = once(prior["runner"](), 'binder_scratch=arm == "B"', 'binder_scratch=True, start_match=arm == "B"')
    s = once(s, "固定坐标与缺失协议查找，仅绑定工作区 A/B", "固定上轮绑定候选，仅起点执行器 A/B")
    s = once(s, "binder-results.json", "start-match-results.json")
    s = once(s, "    batch = s3.stock_batch(WORK, SEM)", """    name = "start_match.py"
    edges[name] = edge(Path(__file__).with_name(name), profiles)
    assert edges[name]["output"] == "f1e38a6869c3c90e63eb41eccc2e771089dd005aacb3c689d839f7ed3e92827d"
    batch = s3.stock_batch(WORK, SEM)""")
    compile(s, "run.py", "exec")
    return s


def verify():
    base = prior["verify"]()
    assert base == json.loads((WORK / "binder-inputs.json").read_text())
    expected = tree(prior["RIGHT"])
    assert TEST not in expected and sha(HERE / "controls.cs.txt") == CHECK
    expected[TEST] = CHECK
    assert tree(LEFT) == expected
    for name, (old, new) in FILES.items():
        cs = "runtime/RyuPy.Runtime/" + name + ".cs"
        assert expected[cs] == old
        expected[cs] = new
    assert tree(RIGHT) == expected
    assert sha(SCRIPT.with_name("start_match.py")) == BULK == sha(HERE / "start_match.py")
    assert SCRIPT.read_text() == runner()
    return dict(base=base["base"], prior_overlay=base["common_overlay"], binder=base["source_sha256"]["B"],
                coordinates=True, optional_special=True, binder_scratch=True, start_match={"A": False, "B": True},
                files=FILES, test=CHECK, bulk=BULK, runner=sha(SCRIPT), promotion=False,
                unresolved=["split surrogate pairs in ordinary str subjects", "empty pattern with pos > endpos"])


def prepare():
    prior["prepare"]()
    prior["RECEIPT"].rename(WORK / "binder-inputs.json")
    for path in (LEFT, RIGHT):
        shutil.copytree(prior["RIGHT"], path)
        shutil.copyfile(HERE / "controls.cs.txt", path / TEST)
    for name, (old, new) in FILES.items():
        cs = RIGHT / "runtime/RyuPy.Runtime" / (name + ".cs")
        assert sha(cs) == old
        cs.write_text(change(name, cs.read_text()))
        assert sha(cs) == new
    SCRIPT.parent.mkdir()
    SCRIPT.write_text(runner())
    shutil.copyfile(HERE / "start_match.py", SCRIPT.with_name("start_match.py"))
    RECEIPT.write_text(json.dumps(verify(), indent=2) + "\n")


def postcheck():
    assert json.loads(RECEIPT.read_text()) == verify()
    required = {"PyRegexStartMatchTests": 2, "BinderScratchTests": 8, "PyOptionalLookupTests": 3,
                "PyFunctionDefaultsTests": 4}
    for arm in "AB":
        for profile in ("out", "codec"):
            path = OUT / "semantic" / (arm + "-" + profile + ".trx")
            rows = ET.parse(path).findall(".//{*}UnitTestResult")
            assert rows and all(row.get("outcome") == "Passed" for row in rows)
            names = [row.get("testName") for row in rows]
            for group, count in required.items():
                assert sum(n.startswith("RyuPy.Runtime.Tests." + group + ".") for n in names) == count
            assert any("OrdinaryPatternAndMatchFieldSetsAndNonvirtualLoopsStayBounded" in n for n in names)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        prepare()
    else:
        assert sys.argv[1:] == ["verify"]
        postcheck()
