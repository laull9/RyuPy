"""Two independent axes: (private names, module layout). Never qualify a package from this."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PRIVATE = HERE.parent / "class_private"
AXIS = runpy.run_path(str(PRIVATE / "gate.py"))
GUARD = runpy.run_path(str(HERE / "controls.py"))["GUARD"]


def differential(cli, source, destination, refusal=None):
    oracle = subprocess.run([sys.executable, "-IBS", source], capture_output=True, timeout=30, check=True)
    if oracle.stderr:
        raise RuntimeError(oracle.stderr)
    actual = AXIS["run"](cli, source.stem if source.parent == PRIVATE else "carrier",
                         source.read_bytes(), destination, failure=refusal)
    if not refusal and actual != oracle.stdout:
        raise RuntimeError((source, oracle.stdout, actual))
    return {"sha256": sha256(source.read_bytes()).hexdigest(), "refusal": refusal,
            "cp_stdout_sha256": sha256(oracle.stdout).hexdigest()}


def cell(tag, cli, destination):
    private, layout = [bit == "1" for bit in tag]
    AXIS["check"](cli, private, destination)
    rows = {
        "carrier": differential(cli, HERE / "axis.py", destination, None if layout else GUARD),
        "dunders": differential(cli, PRIVATE / "dunder_case.py", destination),
        "nested_class": differential(cli, PRIVATE / "nested_case.py", destination,
                                     "[E0100] Error: 定义位置类暂不支持需要私名改写的标识符"),
        "parameter": differential(cli, PRIVATE / "param_case.py", destination,
                                  None if private else "TypeError: put() got an unexpected keyword argument '_Caps__arg'"),
    }
    (destination / "matrix.json").write_text(json.dumps(rows, indent=2))
    print(tag, "private =", private, "module layout =", layout, flush=True)


def verify(root):
    def evidence(folder):
        path = root / folder / "module_layout"
        return json.loads((path / "evidence.json").read_text())

    jit, proof, packed = map(evidence, ("jit", "attribution", "onefile"))
    if jit["cli_sha256"] != packed["cli_sha256"] or jit["runtime_sha256"] != packed["runtime_sha256"]:
        raise RuntimeError("native CLI/runtime changed between JIT and packaging")
    for key in ("cli_sha256", "runtime_sha256"):
        if jit[key] == proof[key]:
            raise RuntimeError(("proof and non-probe collision", key))
    for key in ("source_sha256", "entry_sha256", "archive_sha256"):
        if len({data[key] for data in (jit, proof, packed)}) != 1:
            raise RuntimeError(("source mismatch", key))
    if any(data["cil_entry_probe"] is not False for data in (jit, packed, packed["standalone"])):
        raise RuntimeError("normal run contains probe records")
    if proof["cil_witness_entries"] != 83 or proof["cil_unknown"] != 0:
        raise RuntimeError("bad attribution")
    for folder in ("jit", "attribution", "onefile"):
        for stream in ("verified.stdout", "verified.stderr"):
            if (root / folder / "module_layout" / stream).read_bytes() != (root / "cp" / "module_layout" / stream).read_bytes():
                raise RuntimeError(("oracle mismatch", folder, stream))
    print("unprobed JIT + two native layouts; attribution only in separate JIT", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bin", type=Path)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    options = parser.parse_args()
    if "RYUPY_RUNTIME_DIR" in os.environ:
        raise RuntimeError("use embedded runtimes only")
    if options.verify:
        verify(options.evidence)
    else:
        for tag in ("00", "10", "01", "11"):
            cell(tag, (options.bin / ("cli-" + tag)).resolve(), options.evidence / tag)
