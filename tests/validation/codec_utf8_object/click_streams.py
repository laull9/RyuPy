"""只让真实 CPython + 锁定 Click 验证不同流能力；不是 UTF-8 私有层的通过证据。"""
import codecs
from hashlib import sha256
import io
from pathlib import Path
import sys
import tarfile
import tempfile
from types import SimpleNamespace

if (not __debug__ or sys.implementation.name != "cpython"
        or sys.version_info[:3] not in ((3, 9, 25), (3, 12, 13))):
    raise ValueError(sys.version)
archive = Path(sys.argv[1])
if sha256(archive.read_bytes()).hexdigest() != "ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de":
    raise ValueError("Click source identity")

with tempfile.TemporaryDirectory() as tmp:
    with tarfile.open(archive) as tar:
        tar.extractall(tmp, filter="data")
    source = Path(tmp) / "click-8.1.7/src"
    sys.path.insert(0, str(source))
    import click._compat as compat

    assert Path(compat.__file__) == source / "click/_compat.py"
    for spelling, canonical, expected in (("646", "ascii", "c3a9"), ("latin-1", "iso8859-1", "e9"),
                                          ("utf-8", "utf-8", "c3a9")):
        raw = io.BytesIO()
        original = io.TextIOWrapper(raw, encoding=spelling, errors="strict")
        key = codecs.lookup(spelling)
        assert original.encoding == spelling and key.name == canonical
        misconfigured = canonical == "ascii"
        assert compat.is_ascii_encoding(spelling) is misconfigured
        assert compat._stream_is_misconfigured(original) is misconfigured
        selected = compat.get_best_encoding(original)
        assert selected == ("utf-8" if misconfigured else spelling)
        writer = compat._force_correct_text_writer(original, None, None, force_writable=True)
        assert (writer is original) is not misconfigured
        assert writer.encoding == selected and writer.errors == ("replace" if misconfigured else "strict")
        writer.write("é")
        writer.flush()
        assert raw.getvalue().hex() == expected
        print(spelling, key.name, writer is original, writer.encoding, writer.errors, raw.getvalue().hex())
        if writer is not original:
            writer.detach()
        assert original.detach() is raw
        raw.close()

    # 原始查询未命中必须抛错，Click 自己吞掉 LookupError 并不等于查找本身成功。
    unknown = "Example / Unregistered+42"
    try:
        codecs.lookup(unknown)
    except LookupError as error:
        assert type(error) is LookupError and str(error) == "unknown encoding: " + unknown
        print(type(error).__name__, str(error))
    else:
        raise AssertionError("unexpected fallback")
    assert not compat.is_ascii_encoding(unknown)
    assert compat.get_best_encoding(SimpleNamespace(encoding=unknown)) == unknown
    calls = []

    def search(name):
        calls.append(name)
        if name == "example_unregistered_42":
            return codecs.lookup("ascii")

    codecs.register(search)
    assert codecs.lookup(unknown) is codecs.lookup("ascii")
    assert compat.is_ascii_encoding("EXAMPLE-unregistered_42")
    assert compat.get_best_encoding(SimpleNamespace(encoding=unknown)) == "utf-8"
    assert calls == ["example_unregistered_42"]
    print("custom", calls[0], "ascii", "utf-8")
