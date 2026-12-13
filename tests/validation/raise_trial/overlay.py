"""只在固定提交的临时分离工作树试验；逐个锚点和输入、输出散列均须一致。"""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

BASE = 'a98500f59445cde0612de22d5457f5354b970cf3'
TREE = '7d1c9529144d10f54b706624238b1c62fa5b5d13'
HERE = Path(__file__).resolve().parent
RUST = Path('crates/ryupy-mir/src')
CS = Path('runtime/RyuPy.Runtime')
HASHES = {
    RUST / 'build_stmts.rs': (
        'd8d8dd6464b9a15aeb43d32ae860801ace21b1f8ee1fad65f97b9462181211a5',
        '69f18287133372d3e9e475f1ae986cb49850c6cc2ccd5d093b6b8f2730d36d53'),
    RUST / 'fixed_runtime_abi.rs': (
        'ecc19e7d0474cfacc639950863d1353a4ab6183dccfbfcaf4a0d9d8df88510f5',
        '1757c2b85381303e3bac90f7a8fa96991d7e5dedee50b235add6cf535a6f4a50'),
    CS / 'PyErrors.cs': (
        '9c762945ac49b08ec8e9b316ec24d22b580d99887dec1b93e0aa9068cf32e918',
        '7a83bb26b9a9598237b3929a7eeb8cb071e0fe9cbffacd1ee8f13e21e2f71ba2'),
    CS / 'PyExceptionMatch.cs': (
        '2c5147d7ddb314bbb227a7ddc59815c7ce294626af8dc78738bb48e33ee91a50',
        'ab5b217cfacee24bd57feaf879e6769f37a2f847681465c39606ef5195d228be'),
}


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def digest(data):
    return sha256(data).hexdigest()


def between(source, start, end, body):
    if source.count(start) != 1 or source.count(end) != 1:
        raise RuntimeError(('不唯一的锚点', start, end))
    a = source.index(start) + len(start)
    return source[:a] + body + source[source.index(end, a):]


def before(source, anchor, body):
    if source.count(anchor) != 1:
        raise RuntimeError(('不唯一的锚点', anchor))
    return source.replace(anchor, body + anchor)


def transform(path, old):
    if path.name == 'build_stmts.rs':
        text = between(old, """                let value_op = match value {
                    Some(expr) => {
""", """                        let dest = self.alloc_temp(MirType::Dynamic);
                        #[cfg(not(feature = "trace-adapter-test"))]
                        let prepare""", """                        // 先按源码顺序保存两个表达式，再实例化异常类。原因表达式可能重绑目标或抛错。
                        let boxed = if let Some(reason) = cause {
                            let target = self.freeze_expression(*expr);
                            let source = self.freeze_expression(*reason);
                            self.expr_builder().runtime_call(
                                RuntimeFn::WithCause,
                                vec![target, source],
                                MirType::Dynamic,
                            )
                        } else {
                            let ty = self.expr_builder().ty_of(*expr);
                            let raw = self.expr_builder().build_expr(*expr);
                            self.expr_builder().coerce(raw, &ty, &MirType::Dynamic)
                        };
""")
        return between(text, """                        Operand::Local(dest)
                    }
                };
""", """            }
            StmtKind::Try {
                body,""", """                self.terminate_current(Terminator::Raise {
                    value: Some(value_op),
                    cause: None,
                });
""")
    if path.name == 'fixed_runtime_abi.rs':
        return before(old, '    if runtime == RuntimeFn::PackageKeyGuard {\n        return Some((', """    if runtime == RuntimeFn::WithCause {
        return Some((&[MirType::Dynamic, MirType::Dynamic], MirType::Dynamic));
    }
""")
    if path.name == 'PyErrors.cs':
        return between(old, """    public static PyBaseException WithCause(object exception, object? cause)
    {
""", """    /// <summary>
    /// 用户异常的""", """        // 两个表达式都求值之后，才依次实例化异常类。原因无效时不得改写目标的上下文或栈。
        var ex = ExplicitOperand(exception, false);
        var reason = cause is null or PyNone ? null : ExplicitOperand(cause, true);
        return ex.WithCause(reason);
    }

    private static PyBaseException ExplicitOperand(object? value, bool cause)
    {
        if (value is PyBaseException error) return error;
        if (!PyExceptionMatch.IsLocalExceptionClass(value))
            throw (PyTypeError)PrepareRaise(new PyTypeError(cause
                ? "exception causes must derive from BaseException"
                : "exceptions must derive from BaseException"));
        try
        {
            // 复用真实零参调用，包括需要参数的专用异常；不可用空消息伪造成功。
            return PyOps.CallValue(value, [], [], []) as PyBaseException
                ?? throw new PyTypeError("exceptions must derive from BaseException");
        }
        catch (PyBaseException failure)
        {
            Prepare(failure);
            throw;
        }
    }

""")
    if path.name == 'PyExceptionMatch.cs':
        return before(old, '    private static void Validate(object? target)', """    // 仅允许运行时真实的本地异常类，不能按类名、可调用性或工厂存在与否判定。
    internal static bool IsLocalExceptionClass(object? value) =>
        value is PyType type && NativeTargets.ContainsKey(type)
        || value is PyClass { HasForeignHierarchy: false } cls && HasBuiltinAncestor(cls, "BaseException");

""")
    raise ValueError(path)


def main():
    mode, = sys.argv[1:]
    temp = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    root = Path.cwd()
    if mode not in ('prepare', 'audit') or root != temp / 'raise-B' or root in HERE.parents:
        raise RuntimeError('只能操作临时实验树')
    if git('rev-parse', 'HEAD', 'HEAD^{tree}').splitlines() != [BASE, TREE]:
        raise RuntimeError('提交或树身份不一致')
    if git('rev-parse', '--abbrev-ref', 'HEAD') != 'HEAD' or not (root / '.git').is_file():
        raise RuntimeError('必须是分离工作树')
    if mode == 'prepare':
        if git('status', '--porcelain', '--ignored'):
            raise RuntimeError('初始工作树不干净')
        planned = {}
        for path, (initial, final) in HASHES.items():
            data = path.read_bytes()
            if path.is_symlink() or digest(data) != initial:
                raise RuntimeError(('输入散列', path))
            new = transform(path, data.decode()).encode()
            if digest(new) != final:
                raise RuntimeError(('输出散列', path))
            planned[path] = new
        for path, new in planned.items():
            path.write_bytes(new)
    if set(git('diff', '--name-only', 'HEAD').splitlines()) != set(map(str, HASHES)):
        raise RuntimeError('出现预期之外的产品改动')
    git('diff', '--check', 'HEAD')
    permitted = set()
    if mode == 'audit' and os.environ.get('LANE') == 'checks':
        permitted = {'crates/ryupy-mir/tests/raise_contract.rs',
                     'runtime/RyuPy.Runtime.Tests/PyExplicitCauseTests.cs'}
    if set(git('ls-files', '--others', '--exclude-standard').splitlines()) - permitted:
        raise RuntimeError('存在额外未跟踪输入')
    for path, (initial, final) in HASHES.items():
        if path.is_symlink() or digest(path.read_bytes()) != final:
            raise RuntimeError(('产物散列', path))
        print(path, initial, final)


if __name__ == '__main__':
    main()
