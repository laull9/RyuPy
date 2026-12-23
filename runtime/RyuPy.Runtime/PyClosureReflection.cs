// 编译器Env中的object[1]永远是唯一值槽；公开cell只是冷身份适配器，不迁移/复制值或改变热调用。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
using System.Threading;

namespace RyuPy.Runtime;

internal static class PyClosureReflection
{
    private sealed record Layout(int[] Order);
    private sealed record OwnedLayout(CompiledCodeSource Source, Layout Layout);
    private static readonly ConditionalWeakTable<PySignature, Layout> Layouts = new();
    private static ConditionalWeakTable<PySignature, OwnedLayout>? OwnedLayouts;
    // 只对新域实际创建并验证的函数登记已存在的owner对象，无普通函数布局或热调用开销。
    private static ConditionalWeakTable<PyFunction, PyFunctionOwner>? OwnedFunctions;
    private static readonly ConditionalWeakTable<object?[], PyCell> Cells = new();
    private static readonly ConditionalWeakTable<PyFunction, PyTuple> Tuples = new();

    // 普通Legacy/旧Instance只读cell不会初始化新域的表；实际签发才分配。
    private static ConditionalWeakTable<PySignature,OwnedLayout> OwnedLayoutTable()
    {
        if(Volatile.Read(ref OwnedLayouts) is { } existing)return existing;
        var created=new ConditionalWeakTable<PySignature,OwnedLayout>();
        return Interlocked.CompareExchange(ref OwnedLayouts,created,null) ?? created;
    }

    private static ConditionalWeakTable<PyFunction,PyFunctionOwner> OwnedFunctionTable()
    {
        if(Volatile.Read(ref OwnedFunctions) is { } existing)return existing;
        var created=new ConditionalWeakTable<PyFunction,PyFunctionOwner>();
        return Interlocked.CompareExchange(ref OwnedFunctions,created,null) ?? created;
    }

    private static Layout CreateLayout(string[] names)
    {
        var unique=new HashSet<string>(StringComparer.Ordinal);
        var indices=new int[names.Length];
        for(int index=0;index<names.Length;index++)
        {
            if(string.IsNullOrEmpty(names[index]) || !unique.Add(names[index]))
                throw new PyRuntimeError("closure layout contains invalid capture names");
            indices[index]=index;
        }
        // CP的co_freevars按Unicode码点顺序；编译器内部Env仍维持原先发现顺序。
        Array.Sort(indices,(a,b)=>PyUnicodePoints.Compare(names[a],names[b]));
        return new Layout(indices);
    }

    internal static void Register(PySignature signature,string[] names)
    {
        if (!PyFunctionDefinition.IsOrdinarySourceDefinition(signature) || names.Length==0)
            throw new PyRuntimeError("closure layout requires a real ordinary captured definition");
        var layout=CreateLayout(names);
        try {Layouts.Add(signature,layout);}
        catch(ArgumentException) {throw new PyRuntimeError("closure layout is already registered");}
    }

    internal static void RegisterOwned(PySignature signature,CompiledCodeSource source,string[] names)
    {
        if (!PyFunctionDefinition.IsInstanceSourceDefinition(signature,source) || names is null)
            throw new PyRuntimeError("owned closure layout requires a real instance definition");
        try {OwnedLayoutTable().Add(signature,new OwnedLayout(source,CreateLayout(names)));}
        catch(ArgumentException) {throw new PyRuntimeError("owned closure layout is already registered");}
    }

    internal static void TryPublishOwned(PyFunction f)
    {
        if(f.Body.Target is not PyFunctionOwner owner
            || Volatile.Read(ref OwnedLayouts) is not { } layouts
            || !layouts.TryGetValue(f.Signature,out var layout))return;
        var state=owner.Context.State;
        if(PyProvider.Current is not null || state.NativeGlobals is null
            || state.ForeignGlobals is not null || state.ForeignModule is not null
            || state.Code is not {StockEntry:false,StockModule:false,IsPackage:false} code
            || code.Name=="__main__" || code.Name.Contains('.'))return;
        PyCallerSource caller;
        // 不可核的外来/旧宿主照常得到函数对象，只不授予公开cell。
        try {caller=PyTraceback.CallerSource(1);}
        catch(PyRuntimeError){return;}
        if(!ReferenceEquals(caller.Code,layout.Source) || !ReferenceEquals(caller.Globals,state.Globals))return;
        PyModuleInstanceState? actual=caller.Origin switch
        {
            ModuleExecutionSource module when module.InstanceContext is { } context
                && ReferenceEquals(module.Module,context.State) => context.State,
            PyFunction parent when parent.Body.Target is PyFunctionOwner enclosing => enclosing.Context.State,
            _=>null
        };
        // 定义点真实State，而非当前sys.modules、模块名或是否已提交；失败旧代仍有自己的cell。
        // builtins重绑可能使捕获context变化，但绝不允许换成另一State。
        if(!ReferenceEquals(actual,state))return;
        OwnedFunctionTable().Add(f,owner);
    }

    internal static object Read(PyFunction f)
    {
        if(f.Body.Target is PyFunctionOwner owner)
        {
            if(Volatile.Read(ref OwnedFunctions) is not { } functions
                || !functions.TryGetValue(f,out var actual) || !ReferenceEquals(actual,owner)
                || Volatile.Read(ref OwnedLayouts) is not { } layouts
                || !layouts.TryGetValue(f.Signature,out var owned))
                throw new PyNotImplementedError("instance function closure reflection is not supported");
            return ReadLayout(f,owned.Layout);
        }
        if (!PyFunctionDefinition.IsOrdinarySourceDefinition(f.Signature))
            throw new PyNotImplementedError("function closure reflection requires a verified ordinary definition");
        if (!Layouts.TryGetValue(f.Signature,out var layout))
        {
            if (f.Env is null) return PyNone.Instance;
            // 隐式类cell或未认证的其它Env：不得读取普通属性字典中的假__closure__。
            throw new PyNotImplementedError("function closure capture layout is not available");
        }
        return ReadLayout(f,layout);
    }

    private static object ReadLayout(PyFunction f,Layout layout)
    {
        if(layout.Order.Length==0)
        {
            if(f.Env is null)return PyNone.Instance;
            throw new PyRuntimeError("function closure does not match its capture layout");
        }
        if (f.Env is not { } env || env.Length!=layout.Order.Length)
            throw new PyRuntimeError("function closure does not match its capture layout");
        if (Tuples.TryGetValue(f,out var existing)) return existing;
        // 先核全表真实cell，之后才公开；不从名字/当前模块查找另一次定义。
        foreach(object? slot in env)
            if (slot is not object?[] {Length:1})
                throw new PyRuntimeError("function closure contains an invalid cell");
        var visible=new object?[env.Length];
        for(int index=0;index<visible.Length;index++)
        {
            var actual=(object?[])env[layout.Order[index]]!;
            visible[index]=Cells.GetValue(actual,static cell=>new PyCell(cell));
        }
        return Tuples.GetValue(f,_=>new PyTuple(visible));
    }
}

internal sealed class PyCell(object?[] value) : PyNativeObject
{
    [ThreadStatic] private static int _comparisonDepth;
    public override string TypeName => "cell";
    private object? Current => value[0];
    private bool Empty => Current is null or PyUnbound;

    public override object? GetAttr(string name)
    {
        if (name=="cell_contents") return Empty ? throw new PyValueError("Cell is empty") : Current;
        if (name=="__class__") return PyType.Get("cell");
        if (name=="__hash__") return PyNone.Instance;
        int op=name switch {"__eq__"=>PyOps.Eq,"__ne__"=>PyOps.Ne,"__lt__"=>PyOps.Lt,
            "__le__"=>PyOps.Le,"__gt__"=>PyOps.Gt,"__ge__"=>PyOps.Ge,_=>-1};
        if(op>=0) return PyNativeFunctions.Create(name,["other"],[null],1,args=>
            args[0] is PyCell other ? Compare(op,other) : PyNotImplemented.Instance);
        throw Missing(name);
    }

    public override void SetAttr(string name,object? replacement)
    {
        if(name!="cell_contents")throw Missing(name);
        value[0]=replacement ?? PyNone.Instance;
    }
    public override void DelAttr(string name)
    {
        if(name!="cell_contents")throw Missing(name);
        value[0]=PyUnbound.Instance;
    }

    internal object Compare(int op,PyCell other)
    {
        object? left=Current,right=other.Current;
        bool emptyLeft=left is null or PyUnbound,emptyRight=right is null or PyUnbound;
        if(emptyLeft || emptyRight)
        {
            int order=emptyLeft ? (emptyRight ? 0 : -1) : 1;
            return PyOps.BoxBool(op switch {
                PyOps.Eq=>order==0,PyOps.Ne=>order!=0,PyOps.Lt=>order<0,
                PyOps.Le=>order<=0,PyOps.Gt=>order>0,PyOps.Ge=>order>=0,
                _=>throw new PyRuntimeError("invalid cell comparison")
            });
        }
        if(_comparisonDepth>=256)throw new PyRecursionError("maximum recursion depth exceeded in comparison");
        _comparisonDepth++;
        try{return PyOps.CompareValue(op,left!,right!);}
        finally{_comparisonDepth--;}
    }
}

public static partial class PyOps
{
    /// <summary>真实普通源码签名的实际捕获次序冷注册，不创建或复制任何cell。</summary>
    public static void FunctionClosureLayout(object signature,string[] names)
    {
        if(signature is not PySignature target)throw new PyRuntimeError("invalid function closure signature");
        PyClosureReflection.Register(target,names);
    }

    /// <summary>独立实例源码签名的真实闭包顺序，空表同样需要签发。</summary>
    public static void FunctionOwnedClosureLayout(object signature,object source,string[] names)
    {
        if(signature is not PySignature target)throw new PyRuntimeError("invalid owned closure signature");
        PyClosureReflection.RegisterOwned(target,CompiledCodeSource.Require(source),names);
    }
}
