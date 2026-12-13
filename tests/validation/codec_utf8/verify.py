"""私有 UTF-8 严格核心与固定 CPython 的同次差分；没有公开 codecs.lookup。"""
import codecs
import hashlib
import io
import itertools
from pathlib import Path
import subprocess
import sys
import tempfile

UTF8 = codecs.lookup("utf-8")
HERE = Path(__file__).resolve().parent


def points(text):
    return ".".join(format(ord(c), "X") for c in text)


def hex_data(value):
    return (value if isinstance(value, bytes) else value.encode()).hex().upper()


def attempt(action):
    try:
        return action()
    except (UnicodeDecodeError, UnicodeEncodeError) as exc:
        assert exc.encoding == "utf-8" and len(exc.args) == 5
        raw = exc.object
        value = hex_data(raw) if isinstance(raw, bytes) else points(raw)
        return f"{type(exc).__name__}:{value}:{exc.start}:{exc.end}:{exc.reason}:{exc}"


def decode(data, final):
    text, consumed = UTF8.decode(data) if final else codecs.utf_8_decode(data, "strict", False)
    return f"{consumed}:{hex_data(text)}"


def increment(a, b):
    decoder = UTF8.incrementaldecoder()
    records = []

    def state():
        pending, flag = decoder.getstate()
        assert not flag
        records.append(hex_data(pending))

    def step(data, final):
        records.append(attempt(lambda: hex_data(decoder.decode(data, final))))
        state()

    step(a, False)
    saved = decoder.getstate()
    step(b, True)
    step(b"", True)
    decoder.reset()
    state()
    decoder.setstate(saved)
    step(b, False)
    return "|".join(records)


def read(data):
    stream = io.BytesIO(data)
    reader = UTF8.streamreader(stream)
    records = []

    def step(size, chars=-1):
        records.append(attempt(lambda: hex_data(reader.read(size, chars))))
        records.extend((hex_data(reader.bytebuffer), hex_data(reader.charbuffer), str(stream.tell())))

    step(0)
    step(1)
    step(4, 1)
    step(1, 3)
    step(-1)
    step(-1)
    reader.seek(0)
    step(3)
    reader.reset()
    step(-1)
    return "|".join(records)


def encode(text):
    data, consumed = UTF8.encode(text)
    assert UTF8.decode(data) == (text, len(data))
    return f"{consumed}:{hex_data(data)}"


def write(text):
    stream = io.BytesIO()
    writer = UTF8.streamwriter(stream)
    writer.write("A")
    result = attempt(lambda: writer.write(text) or "ok")
    return result + "|" + hex_data(stream.getvalue())


def samples():
    yield "D ", decode(b"", False) + "|" + decode(b"", True)
    for n in (1, 2):
        for data in map(bytes, itertools.product(range(256), repeat=n)):
            yield "D " + hex_data(data), attempt(lambda: decode(data, False)) + "|" + attempt(lambda: decode(data, True))
    for a, b, c, d in itertools.product((0xe0, 0xe1, 0xed, 0xef, 0xf0, 0xf1, 0xf4),
                                       (0x7f, 0x80, 0x8f, 0x90, 0x9f, 0xa0, 0xbf, 0xc0),
                                       (0x7f, 0x80, 0xbf, 0xc0), (None, 0x7f, 0x80, 0xbf, 0xc0)):
        data = b"x" + bytes((a, b, c)) + (b"" if d is None else bytes([d]))
        yield "D " + hex_data(data), attempt(lambda: decode(data, False)) + "|" + attempt(lambda: decode(data, True))
    for start in range(0, 0x110000, 4096):
        text = "".join(chr(i) for i in range(start, start + 4096) if not 0xd800 <= i <= 0xdfff)
        yield "E " + points(text), encode(text)
    for text in ("", "abc\x00", "中𐐀", "é", "\ud800", "\udc00", "𐐀\ud800\udc00", "\ud800𐐀", "x\ud801z"):
        yield "E " + points(text), attempt(lambda: encode(text))
        yield "W " + points(text), write(text)
    for data in (b"", b"abc", "A中𝄞字\r\nX".encode(), b"x\xe4", b"\xed\xa0", b"\xed\xa0\x80",
                 b"a\xff", b"\xf0\x90\x80", b"\xc1\x80", b"\xe0\x80", b"\xf4\x8f\xbf\xbf", b"\xf4\x90"):
        yield "R " + hex_data(data), read(data)
        for i in range(len(data) + 1):
            a = data[:i]
            for b in (data[i:], b"", b"a", b"\xb8\xad", b"\x80", b"\xff"):
                yield f"I {hex_data(a)} {hex_data(b)}", increment(a, b)


def main():
    if sys.implementation.name != "cpython" or sys.version_info[:3] not in ((3, 9, 25), (3, 12, 13)):
        raise ValueError("expected CPython 3.9.25 or 3.12.13")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        subprocess.run(["dotnet", "build", HERE / "Prototype.csproj", "-c", "Release", "--artifacts-path",
                        work / "out", "-p:UseSharedCompilation=false", "-p:NuGetAudit=false"],
                       check=True, timeout=180)
        runtime, = (work / "out/bin/Prototype").rglob("RyuPy.Runtime.Tests.dll")
        with (work / "input").open("wb") as src, (work / "reference").open("wb") as expected:
            for request, result in samples():
                src.write((request + "\n").encode())
                expected.write((result + "\n").encode())
        with (work / "input").open("rb") as src, (work / "actual").open("wb") as actual:
            run = subprocess.run(["dotnet", runtime], check=True, stdin=src, stdout=actual,
                                 stderr=subprocess.PIPE, timeout=150)
            if run.stderr:
                raise ValueError(run.stderr[:500])
        counts = {}
        h = hashlib.sha256()
        with (work / "input").open("rb") as src, (work / "reference").open("rb") as expected, \
                (work / "actual").open("rb") as actual:
            for i, (req, ref, observed) in enumerate(itertools.zip_longest(src, expected, actual)):
                if ref != observed or not req:
                    raise ValueError((i, (req or b"")[:100], (ref or b"")[:250], (observed or b"")[:250]))
                counts[req[:1]] = counts.get(req[:1], 0) + 1
                h.update(observed)
        print(sys.version.split()[0], counts, h.hexdigest())


if __name__ == "__main__":
    main()
