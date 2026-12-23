// 显式绑定没有描述符查找 owner；不把任意接收者的类当作词法声明类。
using System;
using System.Runtime.CompilerServices;
using System.Collections.Generic;

namespace RyuPy.Runtime;

/// <summary>types.MethodType 的独立构造路径；沿用普通方法的真实 Python 类型身份。</summary>
internal sealed class PyExplicitMethod(object target, object receiver) : PyNativeObject, IPyNativeCallable
{
    internal object Function { get; } = target;
    internal object Receiver { get; } = receiver;
    public override string TypeName => "method";

    internal static object Construct(object?[] args, string[] names)
    {
        if (names.Length != 0) throw new PyTypeError("method() takes no keyword arguments");
        if (args.Length != 2) throw new PyTypeError($"method expected 2 arguments, got {args.Length}");
        var f=args[0]; var r=args[1];
        if (f is null or PyClassMethod || !PyFunctools.IsCallable(f)) throw new PyTypeError("first argument must be callable");
        if (r is null or PyNone) throw new PyTypeError("instance must not be None");
        if (Foreign(f) || Foreign(r)) throw new PyNotImplementedError("foreign method bindings are not supported");
        return new PyExplicitMethod(f,r);
    }

    private static bool Foreign(object value) => value is IPyForeignObject or PyInstance { ForeignInstance: not null }
        or PyClass { ForeignClass: not null } or PyClass { HasForeignHierarchy: true }
        or PyBoundMethod { Owner.ForeignClass: not null } or PyBoundMethod { Owner.HasForeignHierarchy: true }
        or PyBoundMethod { Self: IPyForeignObject } or PyBoundMethod { Target: IPyForeignObject };

    public object? Invoke(object?[] args, string[] names, object?[] values)
    {
        // 连续绑定不能重新绑定旧对象或丢原接收者；一次分配保留从里到外的位置顺序。
        int n=1;
        object f=Function;
        while (f is PyExplicitMethod m) { n=checked(n+1); f=m.Function; }
        var combined=new object?[checked(n+args.Length)];
        Array.Copy(args,0,combined,n,args.Length);
        PyExplicitMethod? method=this;
        for (int i=n-1; i>=0; i--) { combined[i]=method!.Receiver; method=method.Function as PyExplicitMethod; }
        // 绑定目标即使不直接使用 super，也可能调用逃逸的裸函数，不得借用外层 TLS。
        // 已经绑定的旧方法仍会在自己的真实调用点按既有协议建立并恢复其上下文。
        if (PyMethodContext.CurrentOwner is null)
            return PyOps.CallValue(f,combined,names,values);
        var owner=PyMethodContext.CurrentOwner; var self=PyMethodContext.CurrentSelf;
        PyMethodContext.SetCurrent(null,null);
        try { return PyOps.CallValue(f,combined,names,values); }
        finally { PyMethodContext.SetCurrent(owner,self); }
    }

    public override object? GetAttr(string name) => name switch
    {
        "__func__" => Function, "__self__" => Receiver, "__class__" => PyType.Get("method"),
        "__eq__" or "__ne__" or "__hash__" or "__call__" => new Member(this,name),
        // 任意实例的特殊槽不能由底层 callable 的同名属性提供；显式元数据走原对象。
        "__name__" or "__qualname__" or "__doc__" or "__dict__" or "__module__" or "__annotations__" or "__get__"
            => PyObject.GetAttr(Function,name),
        _ when !name.StartsWith("__",StringComparison.Ordinal) => PyObject.GetAttr(Function,name),
        _ => throw Missing(name),
    };
    public override void SetAttr(string name,object? value) => throw Mutation(name);
    public override void DelAttr(string name) => throw Mutation(name);
    private PyAttributeError Mutation(string name) => name is "__self__" or "__func__"
        ? new PyAttributeError("readonly attribute") : Missing(name);

    internal bool TrySpecial(string name,out object? method)
    {
        method = name is "__eq__" or "__ne__" or "__hash__" or "__call__" ? new Member(this,name) : null;
        return method is not null;
    }

    private object EqualsMethod(object? other, bool negate)
    {
        object? left=this, right=other;
        if (right is not (PyExplicitMethod or PyBoundMethod)) return PyNotImplemented.Instance;
        bool sameReceiver=true;
        while (!ReferenceEquals(left,right) && (left is PyExplicitMethod || right is PyExplicitMethod)
            && Pair(left,out var lf,out var lr) && Pair(right,out var rf,out var rr))
        {
            // 只积累地址结果，不据此提早返回：函数的比较和异常仍必须发生。
            sameReceiver &= ReferenceEquals(lr,rr);
            left=lf; right=rf;
        }
        bool same=(ReferenceEquals(left,right) || PyHash.Equal(left,right)) && sameReceiver;
        return negate ? !same : same;
    }

    private static bool Pair(object? value,out object? function,out object? receiver)
    {
        if (value is PyExplicitMethod m) {function=m.Function;receiver=m.Receiver;return true;}
        if (value is PyBoundMethod bound)
        {
            if (!PyHash.HasCompiledMethodKey(bound))
                throw new PyNotImplementedError("mixed native method key layouts are not supported");
            function=bound.Target; receiver=bound.Self; return true;
        }
        function=null;receiver=null;return false;
    }

    private long MethodHash()
    {
        // 仅嵌套显式包装分配栈，避免深层包装递归耗尽宿主调用栈；每层独立归一化 -1。
        if (Function is not PyExplicitMethod) return Mix(PyHash.Of(Function),Receiver);
        var receivers=new Stack<object>();
        object inner=this;
        while (inner is PyExplicitMethod method) { receivers.Push(method.Receiver); inner=method.Function; }
        long hash=PyHash.Of(inner);
        while(receivers.TryPop(out object? recv)) hash=Mix(hash,recv);
        return hash;
    }
    private static long Mix(long hash,object self)
    {
        long h=hash^RuntimeHelpers.GetHashCode(self);
        return h==-1 ? -2L : h;
    }

    public override string PythonRepr()
    {
        string? name=null;
        foreach (var key in new[]{"__qualname__","__name__"})
        {
            try { name=PyObject.GetAttr(Function,key) as string; } catch (PyAttributeError) { }
            if (name is not null) break;
        }
        return $"<bound method {name ?? "?"} of {PyRepr.Repr(Receiver)}>";
    }

    private sealed class Member(PyExplicitMethod owner,string name) : IPyNativeCallable
    {
        public object? Invoke(object?[] args,string[] names,object?[] values)
        {
            if (name=="__call__") return owner.Invoke(args,names,values);
            if (names.Length!=0) throw new PyTypeError($"{name}() takes no keyword arguments");
            if (name=="__hash__" && args.Length==0)
                return owner.MethodHash();
            if ((name=="__eq__" || name=="__ne__") && args.Length==1) return owner.EqualsMethod(args[0],name=="__ne__");
            throw new PyTypeError($"{name} expected {(name=="__hash__"?0:1)} arguments, got {args.Length}");
        }
    }
}
