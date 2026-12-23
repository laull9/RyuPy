#if NATIVE_EXEC_UNITS
// 每次编译字符串产生不同常量表。归属跟随函数的实际 context，不随顶层 locals 生命周期消失。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
using System.Numerics;

namespace RyuPy.Runtime;

internal sealed class PyExecConstants
{
    // 模板只允许经过编译器分类的精确不可变类型，绝不调用 Python 哈希或相等协议。
    private sealed class Templates : IEqualityComparer<object>
    {
        internal static readonly Templates Instance=new();
        public new bool Equals(object? a,object? b)
        {
            if(ReferenceEquals(a,b)) return true;
            if(a is null || b is null || a.GetType()!=b.GetType()) return false;
            if(a is double x && b is double y)return BitConverter.DoubleToInt64Bits(x)==BitConverter.DoubleToInt64Bits(y);
            if(a is PyTuple t && b is PyTuple u){
                if(t.Length!=u.Length)return false;
                for(int i=0;i<t.Length;i++)if(!Equals(t.Items[i],u.Items[i]))return false;
                return true;
            }
            return a is long or BigInteger or string or bool && a.Equals(b);
        }
        public int GetHashCode(object key)
        {
            if(key is double d)return HashCode.Combine(1,BitConverter.DoubleToInt64Bits(d));
            if(key is PyTuple tuple){
                HashCode hash=new();hash.Add(2);
                foreach(var v in tuple.Items)hash.Add(v is null ? 0 : GetHashCode(v));
                return hash.ToHashCode();
            }
            return key is long or BigInteger or string or bool ? key.GetHashCode() : RuntimeHelpers.GetHashCode(key);
        }
    }
    private Dictionary<object,object>? _values;
    private ConditionalWeakTable<PySignature,PyNativeCode>? _definitions;
    internal object Load(object template)
    {
        lock(this) {
            _values??=new(Templates.Instance);
            if(_values.TryGetValue(template,out var held))return held;
            object result=template switch {
                long n when n is >= -5 and <=256 => PyOps.BoxInt(n),
                long n=>(object)n,double d=>(object)d,BigInteger n=>(object)n,
                string s=>new string(s.AsSpan()),PyTuple t when t.GetType()==typeof(PyTuple)=>t,
                _=>throw new PyNotImplementedError("unsupported compiled exec constant")
            };
            _values.Add(template,result);return result;
        }
    }
    internal static PyNativeCode? Code(PyFunction f)
    {
        if(f.Body.Target is not PyFunctionOwner { Context.State.ExecConstants: { } owner })return null;
        lock(owner){
            owner._definitions??=new();
            return owner._definitions.GetValue(f.Signature,static s=>PyFunctionDefinition.NewExecCode(s));
        }
    }
}
#endif
