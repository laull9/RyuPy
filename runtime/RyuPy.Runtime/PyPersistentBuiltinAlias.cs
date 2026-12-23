#if NATIVE_COMPILE_UNITS
// 证据附着实际实例的权威字典及源码委托，不附着 Python callable。默认 Runtime 不增加字段或写路径。
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;
public sealed partial class PyDict
{
    private sealed record CodeCapture(WeakReference<PyModuleInstanceState> Owner,PyModuleExecute Origin,string Mode,object Value);
    private Dictionary<string,CodeCapture>? _codeCaptures;
    private void RevokeCodeCapture(object? input,object? stored)
    {
        if(_codeCaptures is not {Count:>0} receipts)return;
        // 比较/哈希用户键可能命中任意实际槽。完成真实写入后才撤销；不重复调用用户协议。
        if(input is not string || stored is not string s)receipts.Clear();
        else receipts.Remove(s);
    }
    internal void RevokeAllCodeCaptures()=>_codeCaptures?.Clear();
    internal bool CodeCaptureExactKeys()
    {
        foreach(object? key in _keys)if(key is not (null or string))return false;
        return true;
    }
    internal void RecordCodeCapture(PyModuleInstanceState state,PyModuleExecute origin,string name,string mode,object value)
    {
        (_codeCaptures??=new(StringComparer.Ordinal))[name]=new(new(state),origin,mode,value);
    }
    internal bool HasCodeCapture(PyModuleInstanceState state,PyModuleExecute origin,string name,string mode,object? value) =>
        _codeCaptures is { } receipts && receipts.TryGetValue(name,out var receipt)
        && receipt.Owner.TryGetTarget(out var owner)&&ReferenceEquals(owner,state)
        && receipt.Origin==origin&&receipt.Mode==mode&&ReferenceEquals(receipt.Value,value);
}

/// <summary>编译器签发的真实普通模块 capture/store/read 私有 ABI。公开槽始终保存原始 Python 对象。</summary>
public static class PyPersistentBuiltinAlias
{
    private static PyModuleExecutionContext Require(object caller,PyModuleExecute origin)
    {
        if(caller is not PyModuleExecutionContext{State:{NativeGlobals:not null,Code:{IsPackage:false,StockEntry:false,StockModule:false} code}} context
            ||code.Name=="__main__"||code.Execute!=origin||PyProvider.Current is not null)
            throw new PyNotImplementedError("persistent builtin capture requires its actual native source owner");
        return context;
    }
    /// <summary>真实赋值在本 ABI 内一次完成；随后仅可选 exact-key 域签发证据。替代 getter 同样保存其原值。</summary>
    public static object Store(object caller,PyModuleExecute origin,object target,string name,string mode)
    {
        var context=Require(caller,origin);
        if(target is not PyGetattrCodeTarget capture)throw new PyRuntimeError("missing captured getter target");
        object? value=capture.ConsumeForStorage(mode,out bool trusted);
        var g=context.State.NativeGlobals!;
        bool exact=trusted&&g.CodeCaptureExactKeys();
        g.Set(name,value);
        if(exact&&g.CodeCaptureExactKeys())g.RecordCodeCapture(context.State,origin,name,mode,value!);
        return PyNone.Instance;
    }
    /// <summary>调用目标先活读；仅本次已证明的真实槽值获得随后一次编译执行授权。</summary>
    public static object Read(object caller,PyModuleExecute origin,string name,string mode)
    {
        var context=Require(caller,origin);
        object? actual=PyModuleInstances.LoadName(context,name);
        bool trusted=context.State.NativeGlobals!.HasCodeCapture(context.State,origin,name,mode,actual);
        return new PyGetattrCodeTarget(actual,mode,trusted);
    }
}
#endif
