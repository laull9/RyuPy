"""仅在隔离归档中切换封闭原生属性表；两个臂均固定使用已验证的 Unicode 坐标候选。"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

if not __debug__:
    raise SystemExit("必须启用断言")

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ["RUNNER_TEMP"]).resolve() / "body-work"
OUT = WORK.parent / "results"
A, B = WORK / "stock", WORK / "optional"
TEST = "runtime/RyuPy.Runtime.Tests/PyOptionalLookupTests.cs"
FILES = {
    "PyNativeObject": [
        "20d79de22df4b93d8fb5f1b66819f0129016f36ac7658af8c07e9a447949bc8e",
        "4ad158277eb4248eb3bf1c0d2b72f317b9ae7c94573799ee4300ad620946614e"
    ],
    "PyNativeSpecial": [
        "676ab59dc772b38a4cbc70138c0ba32f7d772c170e27bbec11d4e20ea7135eb9",
        "d98905ccf3308221158cb35fd5c1a978e0787a83061dfe9242fd44da930bbb2a"
    ],
    "PyRegexMatch": [
        "41d6ec5e9de06d0dcc3e1551a83c8352eec81a732ec160c677707c5e707342ff",
        "fd4b5e67553c7b7ccc1375955721927aa9f9c2d52ff03917677160c063fb7145"
    ],
    "PyRegexPattern": [
        "fd229662e76905067860bfc928a4f0c71d38636796c0b561f0362896552086a6",
        "0de0edd09333a49b033b8e23c842d7fb941bb68ff2ec0edc77342a7168e83d14"
    ],
    "PyDateTimeZone": [
        "24dde1c36a55947dff6bb9e8ff80794ac648534640d80be79855396ad90178bd",
        "97d066c19ef7cebef6bf88decdf6fbc21c5a1fa887e8cf7ccb4458da569e30db"
    ]
}
TESTS = {
    "MissingNoneAndThrowingLookupOrInvocationRemainDistinct",
    "ClosedTypesKeepImplicitAndExplicitLookupSeparate",
    "UserInheritedMethodKeepsExceptionIdentity",
}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def once(s, old, new, count=1):
    assert s.count(old) == count, old
    return s.replace(old, new)


def change(name, s):
    if name == "PyNativeObject":
        s = once(s, "/// <summary>原生标准库", """// 只有闭合的原生属性表可以实现此接口；查找时出现的异常不得冒充“没有属性”。
internal interface IPyNativeAttributeTable
{
    object? LookupOptional(string name);
}

/// <summary>原生标准库""")
        return once(s, "    /// <summary>默认对象", """    // 只有闭合的原生属性表能显式返回缺失标记。null 仍是已找到的 Python 值。
    internal static readonly object AbsentAttribute = new();
    internal object? RequireAttribute(string name)
    {
        object? result = ((IPyNativeAttributeTable)this).LookupOptional(name);
        return ReferenceEquals(result, AbsentAttribute) ? throw Missing(name) : result;
    }

    /// <summary>默认对象""")
    if name == "PyNativeSpecial":
        return once(s, "        try { callable = value", """        if (value is IPyNativeAttributeTable table)
        {
            callable = table.LookupOptional(name);
            if (!ReferenceEquals(callable, PyNativeObject.AbsentAttribute)) return true;
            callable = null;
            return false;
        }
        try { callable = value""")
    assert name in ("PyRegexMatch", "PyRegexPattern", "PyDateTimeZone")
    s = once(s, " : PyNativeObject\n", " : PyNativeObject, IPyNativeAttributeTable\n")
    s = once(s, "public override object? GetAttr(string name) => ",
             """public override object? GetAttr(string name) => RequireAttribute(name);
    object? IPyNativeAttributeTable.LookupOptional(string name) => """)
    return once(s, "_ => throw Missing(name),", "_ => AbsentAttribute,", 2 if name == "PyRegexPattern" else 1)


def runner():
    # 锁住现有的正式闸门；仅订正两臂标签和报告名，不改代码生成、计时、验收或漂移拒绝。
    original = HERE.parent / "coordinate_effect/run.py"
    assert sha(original) == "e8406c8f3a6b2169241a2e46ec0e555ee329eef7906629bad507012f52333b99"
    s = once(original.read_text(), 'coordinates=arm == "B"', 'coordinates=True, optional_special=arm == "B"')
    s = once(s, "仅坐标映射开关 A/B", "固定坐标映射，仅缺失协议查找 A/B")
    s = once(s, "coordinate-results.json", "optional-results.json")
    compile(s, "run.py", "exec")
    return s


def tree(root):
    paths = list(root.rglob("*"))
    assert not any(p.is_symlink() for p in paths)
    return {str(p.relative_to(root)): sha(p) for p in paths if p.is_file()}


def verify():
    source = tree(A)
    expected = source.copy()
    for name, (old, new) in FILES.items():
        path = "runtime/RyuPy.Runtime/" + name + ".cs"
        assert source[path] == old
        expected[path] = new
    assert TEST not in source
    expected[TEST] = sha(HERE / "controls.cs.txt")
    assert tree(B) == expected
    assert (WORK / "runner/run.py").read_text() == runner()
    assert (WORK / "recipe_confirm").samefile(HERE.parent / "recipe_confirm")
    return dict(coordinates=True, optional_special={"A": False, "B": True},
                base="12a17f894d5b582d1f89dcb16bc2b49a3b005da7", inputs=FILES,
                test=expected[TEST], runner=sha(WORK / "runner/run.py"), promotion=False)


def prepare():
    assert A.is_dir() and A.resolve() == A and not B.exists()
    tree(A)
    shutil.copytree(A, B)
    for name, (old, new) in FILES.items():
        path = B / "runtime/RyuPy.Runtime" / (name + ".cs")
        assert sha(path) == old
        path.write_text(change(name, path.read_text()))
        assert sha(path) == new
    shutil.copyfile(HERE / "controls.cs.txt", B / TEST)
    (WORK / "runner").mkdir()
    (WORK / "recipe_confirm").symlink_to(HERE.parent / "recipe_confirm", target_is_directory=True)
    (WORK / "runner/run.py").write_text(runner())
    return verify()


def postcheck():
    state = verify()
    for key in ("out", "codec"):
        tests = ET.parse(OUT / "semantic" / ("optional-" + key + ".trx")).findall(".//{*}UnitTestResult")
        assert len(tests) == len(TESTS) and all(t.get("outcome") == "Passed" for t in tests)
        assert {t.get("testName") for t in tests} == {"RyuPy.Runtime.Tests.PyOptionalLookupTests." + name for name in TESTS}
    assert json.loads((OUT / "optional-inputs.json").read_text()) == state


if __name__ == "__main__":
    if len(sys.argv) == 1:
        (OUT / "optional-inputs.json").write_text(json.dumps(prepare(), indent=2) + "\n")
    else:
        assert sys.argv[1:] == ["verify"]
        postcheck()
