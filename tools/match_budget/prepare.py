"""A=原搜索，B=按长尾预算锚定，M=上一轮立即锚定；只比较 A:B 和独立 M:B 冷启动。"""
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
LOCK = HERE.parent / "start_match"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(LOCK / "prepare.py") == "eed221e465ba3e4bf8f271938ecbb6d5b272bc1c790abbe7583f7fb1e305ea9c"
prior = runpy.run_path(str(LOCK / "prepare.py"))
WORK, OUT, tree, once = (prior[k] for k in ("WORK", "OUT", "tree", "once"))
LEFT, RIGHT, NOW = WORK / "unanchored", WORK / "deferred", WORK / "immediate"
SCRIPT = WORK / "decision/run.py"
TEST = "runtime/RyuPy.Runtime.Tests/PyRegexStartMatchTests.cs"
CHECK = "b48a17b66fd228adb339b23af5815446d3c22468a38b12e46a92481ef99df3ad"
CROSS = "9a59d3ac7a590dcad9c67a65f6a304266e58ef551641e47ae8c9d1127728b4ad"
RECEIPT = OUT / "match-budget-inputs.json"
FILES = {
    "PyRegexPattern": [
        "0de0edd09333a49b033b8e23c842d7fb941bb68ff2ec0edc77342a7168e83d14",
        "99af5f866125c16bf1b12bbe50c82efe017f54fbb84c29e5b3d3fca6af3f67d2",
    ],
    "PyRegexBytes": [
        "768da8026b3f730dcb7d8cf0198b891b23e395a19c14fb7fc43c739380db6a08",
        "b10a22165426a735d98d96bab2242c00872f07ebe3decfce288a6a1ab8935ed8",
    ],
    "PyRegexMutableBytes": [
        "0766bf01838cf55ba24856da75988c3ab1bd02c37701e66c6af5ec7cc72fc840",
        "37fe9ab4705737e666b6e2a77077bead830c24f3e2b39af646da0263b3976f3a",
    ],
}


PLANS = r'''    // 先用原搜索器。长距离未命中累计到翻译长度的一定倍数时，才为 match 再解析一次。
    // 只计被丢弃的 UTF-16 距离，不把前缀命中、短尾或完整模式长度误作实际扫描时间。
    private sealed class AnchoredPlans(Func<Regex> full, int length) : Lazy<Regex>(full)
    {
        private Regex? _atStart;
        private int _remaining = checked(8 * length);

        internal void Charge(int skipped)
        {
            if (skipped <= 32) return;
            int remaining = System.Threading.Volatile.Read(ref _remaining);
            if (remaining <= 0) return;
            // 单个极长输入最多扣一份。并发竞争时允许少计，不能逆转已触发的决策。
            int cost = Math.Min(skipped - 32, length);
            System.Threading.Interlocked.CompareExchange(ref _remaining, remaining - cost, remaining);
        }

        internal Regex Choose(Regex search)
        {
            Regex? current = System.Threading.Volatile.Read(ref _atStart);
            if (current is not null) return current;
            if (System.Threading.Volatile.Read(ref _remaining) > 0) return search;
            lock (this) // 此私有持有者不对外暴露；不锁缓存，不运行回调。
            {
                if (_atStart is not null) return _atStart;
                // \G 只限制本次起点；保留前缀供后顾、^、\A 和边界使用。
                var created = new Regex("\\G(?:" + search.ToString() + ")", search.Options, search.MatchTimeout);
                System.Threading.Volatile.Write(ref _atStart, created);
                return created;
            }
        }
    }

    private Match RunSingle(string method, string subject, int position, bool bytes)
    {
        AnchoredPlans? plan = method == "match" ? _full as AnchoredPlans : null;
        Regex executor = plan is not null ? plan.Choose(_search) : method == "fullmatch" ? _full.Value : _search;
        Match result = bytes ? RunBytes(executor, subject, position) : Run(executor, subject, position);
        if (plan is not null && ReferenceEquals(executor, _search))
            plan.Charge((result.Success ? result.Index : subject.Length) - position);
        return result;
    }

'''


def edit(name,s):
 if name=="PyRegexPattern":
  s=once(s,'// 仅在需要全匹配或空匹配重试时构造辅助执行器，避免每次compile无条件解析三份。','// 仅在需要全匹配、空匹配重试或多次长尾未命中后构造辅助执行器。')
  s=once(s,'_full = new Lazy<Regex>(() => new Regex(', '_full = new AnchoredPlans(() => new Regex(')
  s=once(s,r'")\\z", options, TimeSpan.FromSeconds(2)));',r'")\\z", options, TimeSpan.FromSeconds(2)), translated.Length);')
  mark="    internal object? Apply(string method, object source, int start, int end)"
  s=once(s,mark,PLANS+mark)
  return once(s,'Run(method == "fullmatch" ? _full.Value : _search, text.Text[..text.Offsets[end]], text.Offsets[start])','RunSingle(method, text.Text[..text.Offsets[end]], text.Offsets[start], bytes: false)')
 term='subject' if name=='PyRegexBytes' else 'input'
 return once(s,'RunBytes(method == "fullmatch" ? _full.Value : _search, '+term+', first)','RunSingle(method, '+term+', first, bytes: true)')


def runner():
    # 复用原有的 12 个镜像配对块、CP 校验、漂移拒绝和产物核对。M 不参加主计时。
    s = once(prior["runner"](), "start-match-results.json", "match-budget-results.json")
    s = once(s, "仅起点执行器 A/B", "长尾预算 A/B；冷对照单独 M/B")
    s = once(s, 'else profile + "-B"', 'else profile + "-" + arm')
    s = once(s, '    for arm in "AB":\n        profiles', '    for arm in "ABM":\n        profiles')
    s = once(s, 'len(hashes) == 4', 'len(hashes) == 6')
    s = once(s, '    batch = s3.stock_batch(WORK, SEM)', '''    name = "budget_cross.py"
    edges[name] = edge(Path(__file__).with_name(name), profiles)
    assert edges[name]["output"] == "b09347f9ac285fa99c88258be182499fe62c3ea76d8923f1eac1c2d1dc87dbfa"
    batch = s3.stock_batch(WORK, SEM)''')
    s = once(s, '    for arm in "AB":\n        s3.qualify', '    for arm in "ABM":\n        s3.qualify')
    s = once(s, 'start_match=arm == "B"', 'start_match=arm != "A", budget=arm == "B"')
    s = once(s, '    for arm in "AB":\n        runtime', '    for arm in ("AB" if batch else "ABM"):\n        runtime')
    s = once(s, '        for arm in "AB":\n            exe', '        for arm in ("AB" if doc is None else "ABM"):\n            exe')
    # 单独固定 288 个冷启动样本。A 槽映射 M；B、CP 两槽与主实验完全相同。
    s = once(s, '            for root, _, record, _, _, _, original, _ in tasks.values():', '''            root, proof, primary, jobs, doc, expected, originals, config = tasks["markdown"]
            assert doc and all(set(agents) == set("ABMC") for agents in jobs.values())
            paired = {mode: {"A": agents["M"], "B": agents["B"], "C": agents["C"]}
                      for mode, agents in jobs.items()}
            cold = dict(arm_map={"A": "M", "B": "B", "C": "C"}, oracle=primary["oracle"],
                        timing="invalid-no-result", summary=None, diagnostic_only=True, promotion=False)
            reports["immediate_vs_budget"] = cold
            bad, values = measure(root, proof, cold, paired, doc, expected, originals, config)
            cold["drift"] = bad
            if not bad:
                cold.update(timing="diagnostic-only", summary=values)
            for root, _, record, _, _, _, original, _ in tasks.values():''')
    # 唯一一次新提交复测：固定首次生成脚本的字节、资格、工作量、镜像排列、预算与阈值。
    # 先做同机 M/B 冷诊断，再做 A/B 原入口冷启动，最后 A/B 常驻。拒绝只在独立问题之间隔离。
    assert hashlib.sha256(s.encode()).hexdigest() == "b68b150f5f7b28d904aac1ffc23e9b9f4b4b5b032106094956c83feabfb89c5a"
    s = once(s, '            blocks.check_block(block["before"], block["after"], config)', '''            try:
                blocks.check_block(block["before"], block["after"], config)
            except blocks.GateError as error:
                # 本问题整个样本集作废；不删块、不重测、不生成任何汇总。
                return {"host": str(error)}, None''')
    start = s.index("            for case, args in tasks.items():")
    setup = s.index("            root, proof, primary, jobs,", start)
    end = s.index("            bad, values = measure(", setup)
    s = s[:start] + s[setup:end] + '''            order = ("immediate_vs_budget", "markdown", "batch")
            tasks[order[0]] = (root, proof, cold, paired, doc, expected, originals, config)
            for case in order:
                args = tasks[case]
                bad, values = measure(*args)
                reports[case]["drift"] = bad
                if bad:
                    invalid[case] = bad
                else:
                    findings[case] = values
                # 失败分支同样复核产物、工具与仓库，非测量类错误仍立即终止。
                directory, evidence, report, _, _, _, frozen, _ = args
                assert blocks.files(directory) == frozen and sha256(s3.CLI) == s3.read(evidence / "inputs.json")["cli"]
                assert sha256(Path(sys.executable)) == report["oracle"]["python"]
                subprocess.run(["git", "diff", "--exit-code", "HEAD"], check=True)
            for root, _, record, _, _, _, original, _ in tasks.values():
                assert blocks.files(root) == original and sha256(Path(sys.executable)) == record["oracle"]["python"]
        for case, values in findings.items():
            reports[case].update(timing="diagnostic-only", summary=values)
        if invalid:
            raise ValueError(invalid)
''' + s[s.index("    finally:", end):]
    compile(s, "run.py", "exec")
    return s


def verify():
    base = prior["verify"]()
    assert base == json.loads((WORK / "start-match-inputs.json").read_text())
    assert sha(HERE / "controls.cs.txt") == CHECK
    expected = tree(prior["LEFT"])
    expected[TEST] = CHECK
    assert tree(LEFT) == expected
    for name, (old, new) in FILES.items():
        cs = "runtime/RyuPy.Runtime/" + name + ".cs"
        assert expected[cs] == old
        expected[cs] = new
    assert tree(RIGHT) == expected
    immediate = tree(prior["RIGHT"])
    immediate[TEST] = CHECK
    assert tree(NOW) == immediate
    assert sha(SCRIPT.with_name("start_match.py")) == base["bulk"]
    assert sha(SCRIPT.with_name("budget_cross.py")) == CROSS == sha(HERE / "budget_cross.py")
    assert SCRIPT.read_text() == runner()
    return dict(base=base["base"], prior=base, budget_files=FILES, controls=CHECK, cross=CROSS,
                runner=sha(SCRIPT), promotion=False, arms={"A": "search", "B": "budget", "M": "immediate"},
                primary="retain faster batch and no cold Markdown regression in both modes",
                secondary="compare same-run immediate vs budget cold Markdown separately")


def prepare():
    prior["prepare"]()
    prior["RECEIPT"].rename(WORK / "start-match-inputs.json")
    for path in (LEFT, RIGHT, NOW):
        shutil.copytree(prior["RIGHT"] if path == NOW else prior["LEFT"], path)
        shutil.copyfile(HERE / "controls.cs.txt", path / TEST)
    for name, (old, new) in FILES.items():
        cs = RIGHT / "runtime/RyuPy.Runtime" / (name + ".cs")
        assert sha(cs) == old
        cs.write_text(edit(name, cs.read_text()))
        assert sha(cs) == new
    SCRIPT.parent.mkdir()
    SCRIPT.write_text(runner())
    shutil.copyfile(LOCK / "start_match.py", SCRIPT.with_name("start_match.py"))
    shutil.copyfile(HERE / "budget_cross.py", SCRIPT.with_name("budget_cross.py"))
    RECEIPT.write_text(json.dumps(verify(), indent=2) + "\n")


def postcheck():
    assert json.loads(RECEIPT.read_text()) == verify()
    required = {"PyRegexStartMatchTests": 2, "BinderScratchTests": 8, "PyOptionalLookupTests": 3,
                "PyFunctionDefaultsTests": 4}
    for arm in "ABM":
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
