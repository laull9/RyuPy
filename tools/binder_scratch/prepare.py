"""仅测一般调用的临时分配，返回槽和变长参数仍归各次调用所有。无产品改动。"""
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
LOCK = HERE.parent / "native_optional"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(LOCK / "prepare.py") == "682c69c5ae5be3976699b6bef901a6cca20b0437b0f75c15b0cecdcf570bceb2"
assert sha(LOCK / "controls.cs.txt") == "053dac875bd35f0cfc1b8cad43b26f69b23080dd003762de9ac7f169ec010619"
prior = runpy.run_path(str(LOCK / "prepare.py"))
WORK, OUT, tree, once = (prior[k] for k in ("WORK", "OUT", "tree", "once"))
LEFT, RIGHT = WORK / "left", WORK / "right"
SCRIPT = WORK / "binding/run.py"
CS = "runtime/RyuPy.Runtime/PyCallable.cs"
TEST = "runtime/RyuPy.Runtime.Tests/BinderScratchTests.cs"
OLD = "ab6917a77dde95072f002c2094895d16cdab86110bdfda9fffb1f1c4a4b5b1af"
NEW = "a97bd648ed4352d802de10ef79cd78fccae5a0a12b1b91e5e621a0eca3d4cbb0"
CHECK = "5d12371dd5c31107cdaeb41ebf2a1fd4cf4ba0a75de79c4d53e6f634e5266616"
RECEIPT = OUT / "binder-inputs.json"


def change(s):
    s = once(s, '        int count = signature.Names.Length;\n        var bound = new object?[count];\n        var filled = new bool[count];','''        return BindGeneral(signature, args, kwNames, kwValues, defaults, state);
    }

    // 只有本次绑定内部的值类型工作区可以放在栈上。返回槽、*args 和 **kwargs 仍独立分配，
    // 不跨调用缓存签名、默认值或用户可持有的对象；超长签名保留堆回退。
    private static object?[] BindGeneral(PySignature signature, object?[] args, string[] kwNames,
        object?[] kwValues, object?[] defaults, PyFunctionDefaults? state)
    {
        int count = signature.Names.Length;
        var bound = new object?[count];
        const int StackSlots = 32;
        Span<bool> filled = count <= StackSlots ? stackalloc bool[count] : new bool[count];
        filled.Clear();''')
    s = once(s, '        var positionalSlots = new List<int>();','''        Span<int> positionalSlots = count <= StackSlots ? stackalloc int[count] : new int[count];
        int positionalCount = 0;''')
    s = once(s, 'positionalSlots.Add(i);','positionalSlots[positionalCount++] = i;')
    s = once(s, 'positionalSlots.Count','positionalCount',2)
    for name, typ in [('extraPositional','object?'),('positionalOnlyPassed','string'),('extraKeyword','(string Name, object? Value)'),('missingPositional','string'),('missingKeywordOnly','string')]:
        s = once(s, f'var {name} = new List<{typ}>();',f'List<{typ}>? {name} = null;')
        s = once(s, name+'.Add(',f'({name} ??= []).Add(')
        if typ == 'string':
            s = once(s, name+'.Count > 0',name+' is not null')
    s = once(s, 'new PyTuple([.. extraPositional]);','new PyTuple(extraPositional is null ? [] : [.. extraPositional]);')
    s = once(s, '''            foreach (var (name, value) in extraKeyword)
            {
                dict.Set(name, value);
            }''','''            if (extraKeyword is not null)
            {
                foreach (var (name, value) in extraKeyword)
                {
                    dict.Set(name, value);
                }
            }''')
    return s


def runner():
    s = once(prior["runner"](), 'optional_special=arm == "B"', 'optional_special=True, binder_scratch=arm == "B"')
    s = once(s, "固定坐标映射，仅缺失协议查找 A/B", "固定坐标与缺失协议查找，仅绑定工作区 A/B")
    s = once(s, "未施加任何 S3 overlay 的原样 A", "未施加任何 S3 overlay 的归档参照（非 A）")
    s = once(s, "optional-results.json", "binder-results.json")
    compile(s, "run.py", "exec")
    return s


def verify():
    # 不把实验 A 冒充 stock；从原闸门已逐字节验证的 optional 树重建两臂预期。
    base = prior["verify"]()
    expected = tree(prior["B"])
    assert TEST not in expected and expected[CS] == OLD
    assert sha(HERE / "controls.cs.txt") == CHECK
    expected[TEST] = CHECK
    assert tree(LEFT) == expected
    expected[CS] = NEW
    assert tree(RIGHT) == expected and SCRIPT.read_text() == runner()
    return dict(base=base["base"], common_overlay=base["inputs"], common_test=base["test"],
                coordinates=True, optional_special=True, binder_scratch={"A": False, "B": True},
                source=CS, source_sha256={"A": OLD, "B": NEW}, test=CHECK, runner=sha(SCRIPT), promotion=False)


def prepare():
    prior["prepare"]()
    for path in (LEFT, RIGHT):
        shutil.copytree(prior["B"], path)
        shutil.copyfile(HERE / "controls.cs.txt", path / TEST)
    target = RIGHT / CS
    assert sha(target) == OLD
    target.write_text(change(target.read_text()))
    SCRIPT.parent.mkdir()
    SCRIPT.write_text(runner())
    RECEIPT.write_text(json.dumps(verify(), indent=2) + "\n")


def postcheck():
    assert json.loads(RECEIPT.read_text()) == verify()
    control = {"AliasedInputsAndEscapedVariadicsAreIndependent", "ConcurrentScratchDoesNotCrossCalls",
               "ReenterDuringDefaultLookupAndPreserveExceptionIdentity"}
    control.update(f"RepeatedAndThrowingBindsKeepFreshScratch(n: {n})" for n in (1, 31, 32, 33, 128))
    for arm in "AB":
        for profile in ("out", "codec"):
            path = OUT / "semantic" / (arm + "-" + profile + ".trx")
            rows = ET.parse(path).findall(".//{*}UnitTestResult")
            assert rows and all(row.get("outcome") == "Passed" for row in rows)
            names = [row.get("testName") for row in rows]
            for group, cases in (("BinderScratchTests", control), ("PyOptionalLookupTests", prior["TESTS"])):
                prefix = "RyuPy.Runtime.Tests." + group + "."
                assert sorted(n[len(prefix):] for n in names if n.startswith(prefix)) == sorted(cases)
            assert any(n.startswith("RyuPy.Runtime.Tests.PyFunctionDefaultsTests.") for n in names)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        prepare()
    else:
        assert sys.argv[1:] == ["verify"]
        postcheck()
