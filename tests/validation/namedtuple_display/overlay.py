"""仅在独立临时工作树对 5 个 C# 文件试验；不更改 Cargo/构建选项，不替换 DLL。"""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

EXPECTED = {
    'runtime/RyuPy.Runtime.Tests/PyTypedDisplayTests.cs': (
        None,
        '5105145996d9bc506511ebab449b383411799249d96bf8a5a8fa588d6226f262'),
    'runtime/RyuPy.Runtime/PyListDescriptors.cs': (
        'cde4d09fed64bfca67be3f09e34f9dfc4fa94dcdfdb1f125c6659e4313288e68',
        '42cd254993256759fa9c41a726897731e220917f6b79a7e618607011e60566e0'),
    'runtime/RyuPy.Runtime/PyNamedTupleAttributes.cs': (
        'e8030b45b8707889c5b7b61006fee711e6457f63e2e515945af95a2173100432',
        '2cbb534d6e59b7eca4dd4e1deb35c477cd31572b1d88fd3c3403e25cedf7cad2'),
    'runtime/RyuPy.Runtime/PyRepr.cs': (
        'db1df3996c225313742b7fe43f459352072db496551d3730a0acec8806b367c1',
        'eaabe8d32226dfe1af1a891ad01d8287e5e8a2b9b9667fca8f01093b9d060be9'),
    'runtime/RyuPy.Runtime/PyReprObjects.cs': (
        '0cfed773b72b8286ba58da4aaa4b53d8b1a294d799ce3ee366c34a5a33832293',
        'c876de522916f6986f65279209ddd47e5bf0682a48f9e7cd01dd2456fbb31baf'),
    'runtime/RyuPy.Runtime/PyTypingNamedTupleFinish.cs': (
        'db224c979c15da1a47b1b858c442eaa7ff37f190b135ca7786f76b2713622b75',
        '37a7516393223626306b169cba9bf020caf2fe963871e851feb3f49892cf727e'),
}
TEST = Path('runtime/RyuPy.Runtime.Tests/PyTypedDisplayTests.cs')
ROOT = Path('runtime/RyuPy.Runtime')


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def verify():
    assert set(git('diff', 'HEAD', '--name-only').splitlines()) == set(EXPECTED) - {str(TEST)}
    assert git('ls-files', '--others', '--exclude-standard') == str(TEST)
    for file, (_, post) in EXPECTED.items():
        out = Path(file)
        assert out.resolve() == Path.cwd() / out and sha256(out.read_bytes()).hexdigest() == post, file
        print(file, post)


if not __debug__ or not (Path.cwd() / '.git').is_file():
    raise RuntimeError('只允许临时 worktree，禁用 -O')
if sys.argv[1:] == ['verify']:
    verify()
    raise SystemExit(0)
assert sys.argv[1:] == ['apply'] and not git('status', '--porcelain')
for file, (before, _) in EXPECTED.items():
    f = Path(file)
    assert f.resolve() == Path.cwd() / f and not f.is_symlink()
    if before is None:
        assert not f.exists()
    else:
        assert sha256(f.read_bytes()).hexdigest() == before


def patch(stem, updates):
    path = ROOT / ('Py' + stem + '.cs')
    body = path.read_text()
    for old, new, count in updates:
        assert body.count(old) == count, (stem, old)
        body = body.replace(old, new, 1)
    path.write_text(body)


patch('TypingNamedTupleFinish',[
('''            if (name.StartsWith("__", StringComparison.Ordinal) && name is not ("__doc__" or "__qualname__"))''',
'''            if ((name is "__str__" or "__repr__") && value is PyFunction { UsesSuper: false } method)
                prepared.Layout.SetDisplay(name, method);
            else if (name.StartsWith("__", StringComparison.Ordinal) && name is not ("__doc__" or "__qualname__"))''',1)])
patch('NamedTupleAttributes',[
('''            case "__dict__":''',
'''            case "__str__" when cls.NamedTupleLayout.InheritsObjectStr:
                value = PyBaseObjectMethods.Unbound(name); return true;
            case "__dict__":''',1),
('''        // 没有实例dict''',
'''        if (name == "__str__" && layout.InheritsObjectStr) return PyListDescriptors.Bind(instance, name);
        // 没有实例dict''',1),
('''    internal static string Repr(PyNamedTupleInstance instance) => instance.Class.NamedTupleLayout!.FormatRepr(instance);''',
'''    // 只从已验 typed 私壳接收最终函数引用；类提交后禁止增删，不按可伪造的同名元数据推断。
    private PyFunction? _str, _repr;
    private bool InheritsObjectStr => _repr is not null && _str is null;

    internal void SetDisplay(string name, PyFunction method)
    {
        if (!IsTyped || method.UsesSuper || name is not ("__str__" or "__repr__"))
            throw Unsupported("unsupported NamedTuple display slot");
        if (name == "__str__") _str = method;
        else _repr = method;
    }

    // 源码直接调用 object.__str__(x) 同样走 repr 槽，但直接返回原始值。
    // 只有 Python str()/repr() 等消费端检查结果类型，且报错名取决于消费端。
    internal static object? Display(PyNamedTupleInstance instance, bool asString)
    {
        PyClass owner = instance.Class;
        PyNamedTupleLayout layout = owner.NamedTupleLayout!;
        PyFunction? method = asString ? layout._str ?? layout._repr : layout._repr;
        return method is null ? layout.FormatRepr(instance)
            : PyObject.InvokeBound(method, owner, instance, [], [], []);
    }''',1)])
patch('Repr',[
('PyNamedTupleInstance instance => PyNamedTupleLayout.Repr(instance),',
 'PyNamedTupleInstance instance => PyStringLayout.RequireRaw(NamedTupleObject(instance, true)),',2),
('PyNamedTupleInstance instance => PyNamedTupleLayout.Repr(instance),',
 'PyNamedTupleInstance instance => PyStringLayout.RequireRaw(NamedTupleObject(instance, false)),',1)])
patch('ReprObjects',[
('''        PyInstance instance => StrInstanceObject(instance),''','''        PyNamedTupleInstance tuple => NamedTupleObject(tuple, true),
        PyInstance instance => StrInstanceObject(instance),''',1),
('''    public static object ReprObject(object? value) => value is PyInstance instance
        ? ReprInstanceObject(instance) : Repr(value);''',
'''    public static object ReprObject(object? value) => value switch
    {
        PyNamedTupleInstance tuple => NamedTupleObject(tuple, false),
        PyInstance instance => ReprInstanceObject(instance),
        _ => Repr(value),
    };

    private static object NamedTupleObject(PyNamedTupleInstance value, bool asString) =>
        RequireStringObject(PyNamedTupleLayout.Display(value, asString), asString ? "__str__" : "__repr__");''',1)])
patch('ListDescriptors',[
('''            return PyListProtocols.Invoke(name, self!, rest);''','''            // object.__str__ 显式调用不做 str() 的字符串返回类型校验。
            if (name == "__str__" && self is PyNamedTupleInstance tuple)
                return PyNamedTupleLayout.Display(tuple, asString: false);
            return PyListProtocols.Invoke(name, self!, rest);''',1)])

TEST.write_bytes(Path(__file__).with_name(TEST.name).read_bytes())
verify()
