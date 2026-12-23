// 编译器Env中的object[1]永远是唯一值槽；公开cell只是冷身份适配器，不迁移/复制值或改变热调用。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

internal static class PyClosureReflection
{
    private sealed record Layout(int[] Order);
    private static readonly ConditionalWeakTable<PySignature, Layout> Layouts = new();
    private static readonly ConditionalWeakTable<object?[], PyCell> Cells = new();
    private static readonly ConditionalWeakTable<PyFunction, PyTuple> Tuples = new();

    internal static void Register(PySignature signature,string[] names)
    {
        if (!PyFunctionDefinition.IsOrdinarySourceDefinition(signature) || names.Length==0)
            throw new PyRuntimeError("closure layout requires a real ordinary captured definition");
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
        try {Layouts.Add(signature,new Layout(indices));}
        catch(ArgumentException) {throw new PyRuntimeError("closure layout is already registered");}
    }

    internal static object Read(PyFunction f)
    {
        // 原显式实例/owner的域与错误合同不变；不能从真实Legacy资格推断该域已经开启。
        if (f.Body.Target is PyFunctionOwner)
            throw new PyNotImplementedError("instance function closure reflection is not supported");
        if (!PyFunctionDefinition.IsOrdinarySourceDefinition(f.Signature))
            throw new PyNotImplementedError("function closure reflection requires a verified ordinary definition");
        if (!Layouts.TryGetValue(f.Signature,out var layout))
        {
            if (f.Env is null) return PyNone.Instance;
            // 隐式类cell或未认证的其它Env：不得读取普通属性字典中的假__closure__。
            throw new PyNotImplementedError("function closure capture layout is not available");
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
}
