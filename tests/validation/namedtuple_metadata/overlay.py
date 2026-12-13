"""只叠在既有 display 临时层上。不更改原实验、生产树或命令行 feature。"""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
DISPLAY = HERE.parent / 'namedtuple_display/overlay.py'
FINISH = Path('runtime/RyuPy.Runtime/PyTypingNamedTupleFinish.cs')
LEGACY = Path('runtime/RyuPy.Runtime.Tests/PyTypedDisplayTests.cs')
TEST = LEGACY.with_name('PyTypedMetadataTests.cs')
EXPECTED = {
    FINISH: '2e3ee8777ccbd4b3257f78f1096c07b1895965f2ae9d20e1c5462008c852e8fd',
    LEGACY: 'efc581fd1fac309234eb2ef7cfeda452b177ae7f11d505f4322b7b64e8f09252',
    TEST: 'e7333cf79650c394a3fba422099c722685cbb7e71f19cdd0626c016a10047673',
    FINISH.with_name('PyNamedTupleAttributes.cs'): '2cbb534d6e59b7eca4dd4e1deb35c477cd31572b1d88fd3c3403e25cedf7cad2',
    FINISH.with_name('PyListDescriptors.cs'): '42cd254993256759fa9c41a726897731e220917f6b79a7e618607011e60566e0',
    FINISH.with_name('PyRepr.cs'): 'eaabe8d32226dfe1af1a891ad01d8287e5e8a2b9b9667fca8f01093b9d060be9',
    FINISH.with_name('PyReprObjects.cs'): 'c876de522916f6986f65279209ddd47e5bf0682a48f9e7cd01dd2456fbb31baf',
}


def git(*args):
    return set(map(Path, subprocess.check_output(['git', *args], text=True).splitlines()))


def replace(path, old, new):
    data = path.read_text()
    assert data.count(old) == 1
    path.write_text(data.replace(old, new))


if not __debug__ or not (Path.cwd() / '.git').is_file():
    raise RuntimeError('仅限独立临时 worktree；禁 -O')
assert sys.argv[1:] in (['apply'], ['verify'])
if sys.argv[1] == 'apply':
    assert sha256(DISPLAY.read_bytes()).hexdigest() == '9d6cdbf4f43626fbc24ae354fb07f02365e2559a5184f60b4fcd9bc2aabb1884'
    assert not TEST.exists() and not TEST.is_symlink() and TEST.resolve() == Path.cwd() / TEST
    subprocess.run([sys.executable, '-IBS', DISPLAY, 'apply'], check=True)
    replace(FINISH, '&& name is not ("__doc__" or "__qualname__"))',
            '''&& name is not ("__doc__" or "__qualname__")
                // 仅两个无隐式协议的只读元数据名。保留原描述符；不读值、不合成字段或缓存。
                && !(name is ("__version__" or "__author__")
                    && value is PyProperty { Getter: PyFunction { UsesSuper: false }, Setter: null, Deleter: null }))''')
    # 原 display 实验仍须拒绝该属性。在这里仅将它的负例变为带 setter 的形态，
    # 同名只读形态和其余全部拒绝形态由额外测试分别覆盖。
    replace(LEGACY, 'Reject(name, new PyProperty(fn));',
            'Reject(name, name == "__version__" ? new PyProperty(fn, fn) : new PyProperty(fn));')
    TEST.write_bytes((HERE / TEST.name).read_bytes())

assert git('diff', 'HEAD', '--name-only') == set(EXPECTED) - {TEST, LEGACY}
assert git('ls-files', '--others', '--exclude-standard') == {TEST, LEGACY}
for path, expected in EXPECTED.items():
    assert path.resolve() == Path.cwd() / path and sha256(path.read_bytes()).hexdigest() == expected, path
    print(path, expected)
