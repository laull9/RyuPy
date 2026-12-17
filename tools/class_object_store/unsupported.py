import subprocess, sys, tempfile
from pathlib import Path
source = "from __future__ import annotations\ndef unexpected():\n    print(\"bad\")\n    return 5\nclass Table:\n    letters = \"caba\"\n    entries: unexpected() = {letter: j for (j, letter) in enumerate(letters)}\nprint(Table.entries, Table.__annotations__[\"entries\"])\nprint(\"j\" in Table.__dict__, \"letter\" in Table.__dict__)\n"
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "entry.py"
    path.write_text(source, encoding="utf8")
    cp = subprocess.run([sys.executable, "-IBS", path], capture_output=True, check=True, cwd=tmp)
    jit = subprocess.run([sys.argv[1], "--native", "run", path], capture_output=True, cwd=tmp)
    print("CP", cp.stdout, "JIT", jit.returncode, jit.stdout, jit.stderr.decode(errors="replace"))
    assert (jit.returncode,jit.stdout,jit.stderr) == (0,cp.stdout,b"")
