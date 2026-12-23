from pathlib import Path, WindowsPath, PosixPath
for text in ["", ".", "foo//./bar", "a/../b.txt", "file.", ".hidden", "C:", "C:one", "C:/", "C:/a//./b/../f.txt/", "/folder", "//server/share", "//server/share/f", "D:/中文/数据.txt"]:
    p = Path(text)
    print("p", str(p), p.drive, p.root, p.anchor, p.name, p.suffix, p.stem, str(p.parent), p.parts, p.is_absolute())
for parts in [("C:/a", "q"), ("C:/a", "/b"), ("C:/a", "D:b"), ("//server/share", "q"), ("a", "b"), ("D:", "")]:
    p = Path(parts[0])
    q = p.joinpath(parts[1])
    print("join", str(q), str(p / parts[1]), q.as_posix())
root = Path.cwd()
print("type", isinstance(root, Path), isinstance(root, WindowsPath))
try:
    PosixPath("x")
except NotImplementedError:
    print("other flavor refused")
try:
    root.joinpath(7)
except TypeError:
    print("bad type refused")
p = root.joinpath("neutral.txt")
print(p.exists(), p.is_file(), p.name, p.read_bytes())
print("parent", str(p.parent) == str(root), str(Path("a/../b").absolute()).endswith("a\\..\\b"))
