"""对锁定原件与相同函数片段双重取证。片段不代表 six 或 exec 通过。"""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent


def source(archive, entry):
    assert sha256(entry.read_bytes()).hexdigest() == "dd4a8d034ad6d74d78e1bf3f96a57f8d30ccced78c6b7ff2b33ac91d09968b4a"
    assert sha256(archive.read_bytes()).hexdigest() == "1e61c37477a1626458e36f7b1d82aa5c9b094fa4802892072e49de9c60c4c926"
    with tarfile.open(archive) as tar:
        data = tar.extractfile("six-1.16.0/six.py").read()
    assert sha256(data).hexdigest() == "4ce39f422ee71467ccac8bed76beb05f8c321c7f0ceda9279ae2dfa3670106b3"
    return data


def fixture(data):
    block = b"".join(data.splitlines(keepends=True)[712:722])
    return b"\n" * 711 + b"if True:\n" + block + (HERE / "body.py").read_bytes()


def observe(path):
    result = subprocess.run([sys.executable, "-IBS", path], capture_output=True, timeout=25, check=True)
    assert not result.stderr and result.stdout
    return result.stdout


def main():
    if not __debug__ or sys.implementation.name != "cpython" or sys.version_info[:3] not in ((3, 9, 25), (3, 12, 13)):
        raise RuntimeError("需要固定的两个 CPython 解释器，不能使用 -O")
    archive, entry = map(Path, sys.argv[1:])
    data = source(archive, entry)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "six.py").write_bytes(data)
        original = work / "entry.py"
        original.write_bytes(entry.read_bytes())
        direct = subprocess.run([sys.executable, "-EBS", original], cwd=work, capture_output=True,
                                check=True, timeout=20)
        assert not direct.stderr and sha256(direct.stdout).hexdigest() == "eea0d3f3f438e8f3a0f42f9a9ad48c4a9fdf70afa0e2bf9be10e017676708227"
        sys.path.insert(0, str(work))
        import runpy
        events = []

        def audit(frame, event, arg):
            if event == "call" and frame.f_globals.get("__name__") == "six":
                events.append((frame.f_code.co_filename, frame.f_code.co_name))

        assert "six" not in sys.modules
        sys.setprofile(audit)
        try:
            ns = runpy.run_path(str(original), run_name="__main__")
        finally:
            sys.setprofile(None)
        six = ns["six"]
        assert Path(six.__file__) == work / "six.py"
        assert ("<string>", "<module>") in events
        assert all(name not in ("reraise", "raise_from") for file, name in events)
        assert six.reraise.__globals__ is vars(six) and six.raise_from.__globals__ is vars(six)
        assert six.raise_from.__code__.co_filename == "<string>"
        value, cause = ValueError("target"), TypeError("cause")
        try:
            six.raise_from(value, cause)
        except ValueError as caught:
            assert caught is value and caught.__cause__ is cause and caught.__suppress_context__
            body = caught.__traceback__.tb_next
            assert body.tb_frame.f_code is six.raise_from.__code__ and body.tb_lineno == 3
            assert body.tb_next is None and body.tb_frame.f_locals["value"] is None
        else:
            raise AssertionError("未触发显式原因链")
        probe = work / "probe.py"
        probe.write_bytes(b'import sys\nsys.path.insert(0, __file__.rsplit("/", 1)[0])\nfrom six import reraise\n'
                          + (HERE / "body.py").read_bytes())
        live = observe(probe)
        probe.write_bytes(fixture(data))
        assert observe(probe) == live
        print("registered-not-called", six.reraise.__code__.co_firstlineno, six.raise_from.__code__.co_firstlineno)
        print("reraise", len(live), sha256(live).hexdigest())
        print(live.decode(), end="")


if __name__ == "__main__":
    main()
