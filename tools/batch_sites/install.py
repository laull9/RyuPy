"""在锁定的临时 BATCH_BODY 副本中插入真实 CallMethod0..3 的配对探针。"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "batch_body"))
import stage
from stage import put, require


def main(folder):
    stage.BLOBS.update({
        "PyCollectionMethodCall.cs": "9636bb24274c8502ece00218e3423ca49506079b",
        "PyRegexMatch.cs": "bab48606fdebd443e37442962bd9315bc5aa3ce4",
    })
    stage.main(folder)

    def change(file, old, new):
        p = folder / (file + ".cs")
        p.write_text(put(p.read_text(), old, new))

    change("PyRegexMatch", "private bool BytesDomain =>",
           "internal bool SiteOnlyText => !BytesDomain && _pattern.ScannerPlan is null;\n    private bool BytesDomain =>")
    change("PyTraceback", "BatchProbe.FramePush(origin, file);",
           "BatchProbe.FramePush(origin, file);\n        SiteProbe.Push(_depth, origin);")
    change("PyTraceback", "BatchProbe.Pop(_depth, (int)depth - 1);",
           "SiteProbe.Pop((int)depth - 1);\n            BatchProbe.Pop(_depth, (int)depth - 1);")
    # 另一个程序不含 batch 请求标记。只启用冷定义登记，借用完全相同的 FrameId 判定。
    change("BatchBody", "if (!Detail || Target is null || invalid is not null || !CheckThread()) return 0;",
           """if ((!Detail || Target is null) && !SiteMain) return 0;
        if (invalid is not null || !CheckThread()) return 0;""")
    change("BatchBody", 'w.WriteStartArray("definitions");',
           """DumpDefinitions(w);
        DumpLedger(w);
    }
    private static readonly bool SiteMain = Environment.GetEnvironmentVariable("RYUPY_SITE_TRACE") is not null
        && Environment.GetEnvironmentVariable("RYUPY_SITE_SCOPE") == "main";

    internal static void DumpDefinitions(Utf8JsonWriter w)
    {
        w.WriteString("definition_error", invalid);
        w.WriteStartArray("definitions");""")
    change("BatchBody", 'w.WriteStartArray("parse_body");',
           """}
    private static void DumpLedger(Utf8JsonWriter w)
    {
        w.WriteStartArray("parse_body");""")
    path = folder / "PyPicMethods.cs"
    text = path.read_text()
    for name, count in (("fallback", 1), ("fallbackArgs", 3)):
        call = f"return CallMethodFallback(site, obj, name, {name});"
        require(text.count(call) == count, name)
        text = text.replace(call, f"""bool tracked = SiteProbe.Begin(site, obj, name, {name});
        bool success = false;
        try
        {{
            object? result = CallMethodFallback(site, obj, name, {name});
            success = true;
            return result;
        }}
        finally {{ if (tracked) SiteProbe.End(success); }}""")
    path.write_text(text)
    attr = "object? attribute = PyObject.GetAttr(obj, name);"
    change("PyCollectionMethodCall", attr, """long readToken = SiteProbe.BeforeRead(obj, args, kwNames);
            """ + attr + """
            SiteProbe.AfterRead(readToken, attribute);""")
    enter = "BatchProbe.Enter(BatchProbe.Op.Bind);"
    change("PyCallable", enter, enter +
           "\n        long bindToken = SiteProbe.BeforeBind(signature, args, kwNames, defaults);")
    leave = "BatchProbe.Leave(BatchProbe.Op.Bind, __probeFault);"
    change("PyCallable", leave, "SiteProbe.AfterBind(bindToken, __probeFault); " + leave)
    with (folder / "SiteProbe.cs").open("xb") as writer:
        writer.write((HERE / "Sites.cs.txt").read_bytes())


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
