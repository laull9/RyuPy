"""对精确的隔离 Runtime 套用 S2；生产构建没有这些文件或开关。"""
from pathlib import Path
import hashlib
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "batch_body"))
import stage
from stage import put, require


def main(folder):
    require(folder.name == "RyuPy.Runtime" and folder.parent.name == "runtime" and
            not any((p / ".git").exists() for p in (folder, *folder.parents)), "temporary source only")
    def read_source(name, expected):
        f = folder / name
        require(not f.is_symlink() and f.is_file() and f.stat().st_nlink == 1, name)
        raw = f.read_bytes()
        digest = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        require(digest == expected, name)
        return raw.decode()

    # 只在原有位置实参 1/2/3 已就绪且未走普通实例快路时尝试内部声明。
    methods = read_source("PyPicMethods.cs", "f00772262fc0223dfcb54cacd4afbd25d6dcc61f")
    deque = read_source("PyDeque.cs", "c6924dcd9e44790ae4e45279e7299d79c6703eda")
    for i in range(3):
        marker = f"""        fallbackArgs[{i}] = a{i};
        return CallMethodFallback(site, obj, name, fallbackArgs);"""
        methods = put(methods, marker, f"""        fallbackArgs[{i}] = a{i};
#if RYUPY_EXPERIMENTAL_SEALED_RECIPES
        if (obj is PyNativeObject && Enabled && (uint)site < MaxSites && NativeRecipes.TryCall(obj, name, fallbackArgs, out object? immediate))
            return immediate;
#endif
        return CallMethodFallback(site, obj, name, fallbackArgs);""")
    append = "    private void Append(object? value, bool left)"
    deque = put(deque, append, """#if RYUPY_EXPERIMENTAL_SEALED_RECIPES
    internal static class Ends
    {
        // 单一端点插入族；绝不保留参数数组，Append 原样保存值本身。
        internal static readonly NativeRecipes.Family<PyDeque> Insertion = new(
            ["append", "appendleft"], ["value"], ["posonly"], [null], 1,
            static _ => true,
            static (q, op, b) => { q.Append(b[0], op == "appendleft"); return null; },
            prepareBindingError: false);
    }
#endif
""" + append)
    with (folder / "NativeRecipes.cs").open("xb") as f:
        f.write((HERE / "NativeRecipes.cs.txt").read_bytes())
    (folder / "PyPicMethods.cs").write_text(methods)
    (folder / "PyDeque.cs").write_text(deque)
    # 继承原入口的逐文件验证；三个展开后的文件与已审的 S2 完全相同，否则拒绝。
    stage.BLOBS.update({
        "PyDeque.cs": "b63e58673c0ee1c3887ccf10a4f119b37f24bf3d",
        "NativeRecipes.cs": "d449a63ebf2c3d2167c9746684693284c5e6033b",
        "PyPicMethods.cs": "3b8113e4ccb29d3aecf271e0c86819428d36f99c",
        "PyRegex.cs": "086fb65db05594eb54abd4644acb21b78ccf438e",
        "PyNativeFunctions.cs": "a49ff739b5b8db23324f46d749bc7b2d3d27e0f5",
    })
    stage.main(folder)

    def change(name, marker, replacement):
        f = folder / name
        f.write_text(put(f.read_text(), marker, replacement))

    change("PyTraceback.cs", "BatchProbe.FramePush(origin, file);",
           "BatchProbe.FramePush(origin, file);\n        Allocation.Push(_depth, origin);")
    change("PyTraceback.cs", "BatchProbe.Pop(_depth, (int)depth - 1);",
           "Allocation.Pop((int)depth - 1);\n            BatchProbe.Pop(_depth, (int)depth - 1);")
    change("BatchProbe.cs", "Origin[request] = Thread;", "Origin[request] = Thread;\n            Allocation.Start(request);")
    change("BatchProbe.cs", "            request++;", "            Allocation.End(request);\n            request++;")
    change("NativeRecipes.cs", "            return true;", "            Allocation.Hit(owner);\n            return true;")
    with (folder / "Allocation.cs").open("xb") as f:
        f.write((HERE / "Allocation.cs.txt").read_bytes())


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
