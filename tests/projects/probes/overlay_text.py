"""只在 CI 复制出的 B 工作树应用，在其他地方及定位不唯一时拒绝。"""
import os
import shutil
from pathlib import Path


def apply():
    base = Path.cwd()
    if base != Path(os.environ["RUNNER_TEMP"]).resolve() / "B":
        raise ValueError("not private tree B")
    here = Path(__file__).resolve().parent
    runtime = base / "runtime/RyuPy.Runtime"

    def edit(file, anchor, replacement, n=1):
        path = runtime / file
        data = path.read_text()
        if data.count(anchor) != n:
            raise ValueError((path, anchor))
        path.write_text(data.replace(anchor, replacement))

    # 原 Validate 不变；只有新入口能产生一次单基声明标记，MI 不能接收。
    edit(base / "crates/ryupy-codegen-cil/src/class_refs.rs",
         "@ty::Validate(object)", "@ty::ForDeclaration(object)")
    edit("PyRuntimeBases.cs", "public static class PyRuntimeBases\n{", """public static class PyRuntimeBases
{
    /// <summary>声明专用，不把原生根当成普通类。</summary>
    public static object ForDeclaration(object? value) =>
        ReferenceEquals(value, TextDeclaration.Root) ? TextDeclaration.Token : Validate(value);
""")
    anchor = "        return MakeClassCore(name, bases, null, captureAmbientMetadata: true,"
    edit("PyClassOps.cs", anchor, """        if (ReferenceEquals(bases[0], TextDeclaration.Token))
        {
            var shell = new PyClass(name) { DeclarationRoot = true };
            PyClassNamespaceMetadata.Capture(shell);
            return shell;
        }
""" + anchor)
    anchor = "        if (ForeignCandidate(bases))\n        {"
    edit("PyClassMro.cs", anchor, """        foreach (object? x in bases)
            if (TextDeclaration.BlockBase(x)) throw TextDeclaration.Deny();
""" + anchor)
    anchor = "    private bool _ordinaryFinalized;"
    edit("PyOrdinaryConstruction.cs", anchor, anchor + """
    internal bool DeclarationRoot { get; init; }
    internal bool Declaration
    {
        get
        {
            if (BaseClass is null) return DeclarationRoot;
            var seen = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
            for (PyClass? c = this; c is not null; c = c.BaseClass)
            {
                if (!seen.Add(c)) throw TextDeclaration.Deny();
                if (c.DeclarationRoot) return true;
            }
            return false;
        }
    }""")
    anchor = "    internal void RequireOrdinaryAllocation()\n    {"
    edit("PyOrdinaryConstruction.cs", anchor, anchor + """
        if (Declaration) throw TextDeclaration.Deny();""")
    for anchor, condition in (
        ("    public object? Invoke(object?[] args, string[] kwNames, object?[] kwValues)", "Declaration"),
        ("    private protected PyInstance(PyClass cls, bool skipSlots)", "cls.Declaration"),
        ("    public void SetAttr(string name, object? value)", "_ordinaryFinalized && Declaration"),
        ("    public bool DeleteAttr(string name)", "_ordinaryFinalized && Declaration"),
    ):
        anchor += "\n    {"
        edit("PyClasses.cs", anchor, anchor + f"\n        if ({condition}) throw TextDeclaration.Deny();")
    edit("PySuper.cs", "{ target = owner; Self = self; }", """{
        if (owner.Declaration || self is PyClass { Declaration: true }) throw TextDeclaration.Deny();
        target = owner;
        Self = self;
    }""")
    anchor = "    private static object? GetClassAttr(PyClass cls, string name)\n    {"
    edit("PyObject.cs", anchor, anchor + """
        if (cls.Declaration)
            return TextDeclaration.Attribute(cls, name);""")
    anchor = "    public object? GetAttr(string name) => name switch"
    edit("PyNativeType.cs", anchor, """    internal PyNativeType(string name, Func<object?, bool> accepts)
    {
        Name = name; Module = "_io"; _factory = null; _accepts = accepts;
        _bases = new(StringComparer.Ordinal);
    }
    /// <summary>试验类只公开身份元数据。</summary>
    public object? GetAttr(string name) => TextDeclaration.Native(this)
        ? TextDeclaration.Attribute(this, name) : name switch""")
    anchor = "        (PyNativeType derived, PyNativeType baseType) => derived.IsSubclassOf(baseType),"
    edit("PyBuiltinTypes.cs", anchor, """        (PyClass or PyNativeType, PyNativeType parentType) when TextDeclaration.BlockBase(child)
            => TextDeclaration.Subclass(child, parentType),
""" + anchor)
    shutil.copyfile(here / "TextDeclaration.cs", runtime / "TextDeclaration.cs")


if __name__ == "__main__":
    apply()
