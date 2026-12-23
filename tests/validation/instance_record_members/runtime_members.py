"""只对已核验前像应用成员冷入口和显示槽。"""

def install(change):
    change('runtime/RyuPy.Runtime/PyFunctionDefinition.cs', r'''        try { Definitions.Add(signature, new DefinitionInfo(qualname, firstLine, code)); }
        catch (ArgumentException) { throw new PyRuntimeError("function definition is already registered"); }
    }

    internal static CompiledCodeSource? Source(PySignature signature) =>
        Definitions.TryGetValue(signature, out DefinitionInfo? info) ? info.Source : null;
''', r'''        try { Definitions.Add(signature, new DefinitionInfo(qualname, firstLine, code)); }
        catch (ArgumentException) { throw new PyRuntimeError("function definition is already registered"); }
    }

    internal static bool IsRecordMember(PySignature signature, object source, string name, long line) =>
        Definitions.TryGetValue(signature, out var info) && ReferenceEquals(info.Source, source)
        && info.LexicalQualname == name && info.FirstLine == line && line > 0;

    internal static CompiledCodeSource? Source(PySignature signature) =>
        Definitions.TryGetValue(signature, out DefinitionInfo? info) ? info.Source : null;
''')
    change('runtime/RyuPy.Runtime/PyInstanceRecord.cs', r'''    private sealed class InstanceRecordFrame(string name, PyClass shell, ModuleExecutionSource origin)
        : NamedTupleFrame(name, shell)
    {
        internal void CheckOwner()
        {
            var state = (PyModuleInstanceState)origin.Module;
            if (!ReferenceEquals(origin, PyModuleInstances.RequireRecordOwner(state)))
                throw Unsupported("instance record definition moved between module activations");
        }
    }

    private static bool PlainKeys(PyDict dictionary)
''', r'''    private sealed class InstanceRecordFrame(string name, PyClass shell, ModuleExecutionSource origin)
        : NamedTupleFrame(name, shell)
    {
        internal void Install(string key, object fn, object? decorator, long getter, long line)
        {
            if (getter is not (0 or 1) || key.Length == 0 || key == "property" || Namespace.ContainsKey(key)
                || (key[0] == '_' && !(getter == 1 && key is ("__version__" or "__author__")
                    || getter == 0 && key == "__str__"))
                || Namespace["__annotations__"] is not PyDict fields || fields.Contains(key)
                || fn is not PyFunction { UsesSuper: false } method
                || method.Signature is not { SimplePositional: true, RequiredCount: 1, Names.Length: 1 }
                || !PyFunctionDefinition.IsRecordMember(method.Signature, origin.Source!, Name + "." + key, line)
                || !ReferenceEquals(PyFunctionOwner.GetContext(method).State, origin.Module)
                || !ReferenceEquals(PyFunctionOwner.GetContext(method).State.NativeGlobals, origin.Globals)
                || (getter == 1 ? !ReferenceEquals(decorator, PyOps.BuiltinFunction("property")) : decorator is not null))
                throw Unsupported("instance record requires canonical member, owner and property");
            // 不运行未获授权的装饰器，不重新按名字查找，也不接收已经造好的描述符。
            Namespace.Add(key, getter == 1 ? new PyProperty(method) : method);
        }

        internal void CheckOwner()
        {
            var state = (PyModuleInstanceState)origin.Module;
            if (!ReferenceEquals(origin, PyModuleInstances.RequireRecordOwner(state)))
                throw Unsupported("instance record definition moved between module activations");
        }
    }

    /// <summary>核对原始成员和已冻结的装饰器，再写入本次私壳。</summary>
    public static void RecordMember(object frame, string name, object fn, object? decorator, long getter, long line)
    {
        if (Open(frame) is not InstanceRecordFrame record) throw Unsupported("instance record frame required");
        try { record.Install(name, fn, decorator, getter, line); }
        catch (PyBaseException error) { Abort(frame); throw (PyBaseException)PyErrors.PrepareRaise(error); }
    }

    private static bool PlainKeys(PyDict dictionary)
''')
    change('runtime/RyuPy.Runtime/PyLexicalClassFactory.cs', r'''#endif
            if (current is NamedTupleFrame record)
            {
                if (!PyTypingNamedTuple.TryFinishDefinition(record.Shell))
                    throw Unsupported("invalid NamedTuple namespace");
                current.Phase = 2;
                return record.Shell; // 不能为 tuple 布局启用普通词法类族。
''', r'''#endif
            if (current is NamedTupleFrame record)
            {
                if (!PyTypingNamedTuple.TryFinishDefinition(record.Shell, record is InstanceRecordFrame))
                    throw Unsupported("invalid NamedTuple namespace");
                current.Phase = 2;
                return record.Shell; // 不能为 tuple 布局启用普通词法类族。
''')
    change('runtime/RyuPy.Runtime/PyNamedTupleAttributes.cs', r'''            ? $"<class '{name}.{cls.Name}'>" : $"<class '{cls.Name}'>";
    }

    internal static string Repr(PyNamedTupleInstance instance) => instance.Class.NamedTupleLayout!.FormatRepr(instance);

    internal static PyNotImplementedError Unsupported(string message) =>
''', r'''            ? $"<class '{name}.{cls.Name}'>" : $"<class '{cls.Name}'>";
    }

    internal PyFunction? RecordString;
    internal static string Repr(PyNamedTupleInstance instance) => instance.Class.NamedTupleLayout!.FormatRepr(instance);

    internal static PyNotImplementedError Unsupported(string message) =>
''')
    change('runtime/RyuPy.Runtime/PyRepr.cs', r'''        string s => s,
        // str(异常) 是消息本身，不含类型名（与 CPython 一致）
        PyBaseException exception => StrException(exception),
        PyNamedTupleInstance instance => PyNamedTupleLayout.Repr(instance),
        PyUrlResult result => result.Repr(),
        PyTuple tuple => ReprTuple(tuple),
        PyList list => ReprList(list),
''', r'''        string s => s,
        // str(异常) 是消息本身，不含类型名（与 CPython 一致）
        PyBaseException exception => StrException(exception),
        PyNamedTupleInstance instance => PyStringLayout.RequireRaw(RecordStringObject(instance)),
        PyUrlResult result => result.Repr(),
        PyTuple tuple => ReprTuple(tuple),
        PyList list => ReprList(list),
''')
    change('runtime/RyuPy.Runtime/PyReprObjects.cs', r'''    /// <summary>Python str转换；用户槽返回的真实字符串子类对象不剥离。</summary>
    public static object StrObject(object? value) => value switch
    {
        PyInstance instance => StrInstanceObject(instance),
        PyBaseException exception => StrExceptionObject(exception),
        _ => Str(value),
''', r'''    /// <summary>Python str转换；用户槽返回的真实字符串子类对象不剥离。</summary>
    public static object StrObject(object? value) => value switch
    {
        PyNamedTupleInstance record => RecordStringObject(record),
        PyInstance instance => StrInstanceObject(instance),
        PyBaseException exception => StrExceptionObject(exception),
        _ => Str(value),
''')
    change('runtime/RyuPy.Runtime/PyReprObjects.cs', r'''    /// <summary>Python repr转换；普通用户槽返回的真实字符串子类对象不剥离。</summary>
    public static object ReprObject(object? value) => value is PyInstance instance
        ? ReprInstanceObject(instance) : Repr(value);

    private static object StrExceptionObject(PyBaseException exception)
    {
''', r'''    /// <summary>Python repr转换；普通用户槽返回的真实字符串子类对象不剥离。</summary>
    public static object ReprObject(object? value) => value is PyInstance instance
        ? ReprInstanceObject(instance) : Repr(value);

    private static object RecordStringObject(PyNamedTupleInstance record) =>
        record.Class.NamedTupleLayout!.RecordString is { } method
            ? RequireStringObject(PyObject.InvokeBound(method, record.Class, record, [], [], []), "__str__")
            : PyNamedTupleLayout.Repr(record);

    private static object StrExceptionObject(PyBaseException exception)
    {
''')
    change('runtime/RyuPy.Runtime/PyTypingNamedTuple.cs', r'''            throw PyNamedTupleLayout.Unsupported($"NamedTuple after setting typing.{name} is not supported");
    }

    internal static bool TryFinishDefinition(object value)
    {
        if (value is not PyClass shell || !Definitions.TryGetValue(shell, out Definition? definition)) return false;
        if (definition.Finishing || definition.Failed)
''', r'''            throw PyNamedTupleLayout.Unsupported($"NamedTuple after setting typing.{name} is not supported");
    }

    internal static bool TryFinishDefinition(object value, bool instanceRecord = false)
    {
        if (value is not PyClass shell || !Definitions.TryGetValue(shell, out Definition? definition)) return false;
        if (definition.Finishing || definition.Failed)
''')
    change('runtime/RyuPy.Runtime/PyTypingNamedTuple.cs', r'''        definition.Finishing = true;
        try
        {
            FinishDefinition(shell, definition.OriginalBase);
            Definitions.Remove(shell);
            return true;
        }
''', r'''        definition.Finishing = true;
        try
        {
            FinishDefinition(shell, definition.OriginalBase, instanceRecord);
            Definitions.Remove(shell);
            return true;
        }
''')
    change('runtime/RyuPy.Runtime/PyTypingNamedTupleFinish.cs', r'''        "_make", "_replace", "_asdict", "_source",
    };

    private static void FinishDefinition(PyClass shell, object originalBase)
    {
        RejectTypingOverride("_NamedTuple");
        RejectTypingOverride("tuple");
''', r'''        "_make", "_replace", "_asdict", "_source",
    };

    private static void FinishDefinition(PyClass shell, object originalBase, bool instanceRecord)
    {
        RejectTypingOverride("_NamedTuple");
        RejectTypingOverride("tuple");
''')
    change('runtime/RyuPy.Runtime/PyTypingNamedTupleFinish.cs', r'''            if (Prohibited.Contains(name))
                throw PyNamedTupleLayout.Error(new PyAttributeError("Cannot overwrite NamedTuple attribute " + name));
            if (name is "__module__" or "__name__" or "__annotations__" or "__orig_bases__" || fieldSet.Contains(name)) continue;
            if (name.StartsWith("__", StringComparison.Ordinal) && name is not ("__doc__" or "__qualname__"))
                throw PyNamedTupleLayout.Unsupported($"NamedTuple class slot {name} is not supported");
            if (name == "__qualname__")
                PyClassNamespaceMetadata.ValidateQualname(shell, value, typed: true);
''', r'''            if (Prohibited.Contains(name))
                throw PyNamedTupleLayout.Error(new PyAttributeError("Cannot overwrite NamedTuple attribute " + name));
            if (name is "__module__" or "__name__" or "__annotations__" or "__orig_bases__" || fieldSet.Contains(name)) continue;
            if (instanceRecord && name == "__str__" && value is PyFunction { UsesSuper: false } display
                && PyFunctionDefinition.Source(display.Signature) is { IsInstance: true })
                prepared.Layout.RecordString = display;
            else if (name.StartsWith("__", StringComparison.Ordinal) && name is not ("__doc__" or "__qualname__")
                && !(instanceRecord && name is ("__version__" or "__author__") && value is PyProperty
                    { Getter: PyFunction accessor, Setter: null, Deleter: null }
                    && PyFunctionDefinition.Source(accessor.Signature) is { IsInstance: true }))
                throw PyNamedTupleLayout.Unsupported($"NamedTuple class slot {name} is not supported");
            if (name == "__qualname__")
                PyClassNamespaceMetadata.ValidateQualname(shell, value, typed: true);
''')
    change('runtime/RyuPy.Runtime.Tests/PyInstanceRecordTests.cs', r'''            Assert.Equal(7L, I.LoadName(previous!, "Row"));
        });
    }
}
''', r'''            Assert.Equal(7L, I.LoadName(previous!, "Row"));
        });
    }
    [Fact]
    public void MemberRequiresLexicalSourceOwnerAndFrozenCallableBeforeAnyCall()
    {
        WithRoot(() => PyModules.Import(Register((p, state) =>
        {
            var origin = Assert.IsType<ModuleExecutionSource>(PyTraceback.CallerSource(1).Origin);
            var source = origin.Source!;
            object context = I.CaptureDefinitionContext(state);
            var active = I.LoadName(context, "property");
            object NewFrame()
            {
                var shell = F.PrepareNamedTuple("Label", "Label", context, Root);
                Fields(shell).Set("v", PyType.Get("str"));
                return shell;
            }
            PyFunction Function(string name, object unit, object ctx)
            {
                var sig = PySignature.Create(name, ["row"], ["pos"], ["0"]);
                PyFunctionDefinition.RegisterSource(sig, "Label." + name, 6, unit);
                return I.CreateOwnedFunction(ctx, name, sig, (_, _, _, _, _) => throw new Exception("no callback"), [], false, null);
            }
            var fn = Function("text", source, context);
            var sibling = Function("other", source, context);
            PyFunctionDefinition.SetQualname(sibling, "Label.text");
            var wrong = Function("text", PyTraceback.CreateCodeSource(p, "records/__init__.py", null), context);
            void Reject(object raw, object? prop, long line = 6)
            {
                var shell = NewFrame();
                Assert.Throws<PyNotImplementedError>(() => F.RecordMember(shell, "text", raw, prop, 1, line));
                Assert.Throws<PyNotImplementedError>(() => F.Finish(shell));
            }
            Reject(sibling, active);
            Reject(wrong, active);
            Reject(fn, active, 5);
            Reject(fn, null);
            Reject(fn, sibling);
            Reject(fn, new PyProperty(fn));
            object? alien = null;
            PyModules.Import(Register((_, other) => alien = Function("text", source, I.CaptureDefinitionContext(other))));
            Reject(alien!, active);
            I.StoreName(state, "property", sibling);
            var good = NewFrame();
            F.RecordMember(good, "text", fn, active, 1, 6);
            var cls = Assert.IsType<PyClass>(F.Finish(good));
            Assert.Same(fn, Assert.IsType<PyProperty>(Get(cls, "text")).Getter);
        })));
    }

}
''')
