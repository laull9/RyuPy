"""在同一份输入上核对条件位置、版本边界和锁定 Click 源码中的真实调用栈。"""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent


def observe(source, root):
    script = root / 'probe.py'
    script.write_bytes(source)
    result = subprocess.run([sys.executable, '-IBS', script], capture_output=True,
                            timeout=20, cwd=root, check=True)
    assert not result.stderr and result.stdout
    return result.stdout


def upstream(archive, root):
    # 不改源码、不替换 lookup 或导入行为；传入非字符串的 encoding 使底层自然抛错。
    data = archive.read_bytes()
    assert sha256(data).hexdigest() == 'ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de'
    with tarfile.open(fileobj=BytesIO(data)) as tar:
        tar.extractall(root, filter='data')
    src = root / 'click-8.1.7/src'
    path = src / 'click/_compat.py'
    assert sha256(path.read_bytes()).hexdigest() == 'e77d7c6a04296ede24ae82ac6ea0ce6294d25b32ff6026555108934f4e325e67'
    assert 'click' not in sys.modules
    sys.path.insert(0, str(src))
    import click._compat as compat
    assert Path(compat.__file__) == path

    class Stream:
        encoding = object()
        errors = 'strict'

    try:
        compat._force_correct_text_stream(Stream(), None, None, lambda *_: False, lambda _: None)
    except TypeError as error:
        tb = error.__traceback__.tb_next
        frames = []
        while tb:
            assert Path(tb.tb_frame.f_code.co_filename) == path
            frames.append((tb.tb_frame.f_code.co_name, tb.tb_lineno))
            tb = tb.tb_next
        assert frames == [('_force_correct_text_stream', 250), ('_stream_is_misconfigured', 211),
                          ('is_ascii_encoding', 39)]
        print('source', frames)
    else:
        raise AssertionError('没有到达真实调用位置')


def shift(source):
    seam = b'        stop is not None and gate("nested", True, error, "nested")\n    ):\n'
    modified = seam.replace(b' and gate', b' and\n        gate').replace(b')\n    ):', b')):')
    assert source.count(seam) == 1
    return source.replace(seam, modified)


def main():
    if not __debug__ or not sys.flags.isolated or not sys.flags.no_site:
        raise RuntimeError('需要 -IBS，禁用 -O')
    version = sys.version_info[:3]
    assert sys.implementation.name == 'cpython' and version in ((3, 9, 25), (3, 12, 13))
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source = (HERE / 'conditions.py').read_bytes()
        original = observe(source, root)
        rows = original.decode().splitlines()
        print('cases', len(rows), len(original), sha256(original).hexdigest())
        assert "d ['a', 'b', 'd'] mixed 43 True" in rows
        assert "omit ['open'] miss True" in rows
        assert 'stop [] after 60 True' in rows
        assert "body ['which'] exit_branch 75 True" in rows
        assert "else ['which'] exit_branch 77 True" in rows
        assert rows[-2:] == ['True 128 8 True', '123 True']
        # 只在同一个 if 内换行，后来所有源位置保持不变，不能用语句首行或整体平移通过。
        shifted = observe(shift(source), root)
        old = b"nested ['open', 'nested'] nested 65 True"
        assert original.count(old) == 1 and shifted == original.replace(old, old.replace(b'65', b'66'))
        print('one-site', len(shifted), sha256(shifted).hexdigest())
        truth = observe((HERE / 'truthiness.py').read_bytes(), root)
        line = 19 if version[1] == 9 else 20
        assert truth.decode().splitlines() == ["['call', 'bool'] True True", f'choose {line}', '__bool__ 10 True']
        print('truthiness', version, line)
        upstream(Path(sys.argv[1]), root)


if __name__ == '__main__':
    main()
