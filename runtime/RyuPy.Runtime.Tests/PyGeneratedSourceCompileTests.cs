#if NATIVE_SOURCE_GENERATOR_PROOF
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

// 只验运行时证明消费与替代调用；真实私有origin的发射证据另由实际CLI/PE/OneFile对照验收。
[Collection("生成器帧栈")]
public sealed class PyGeneratedSourceCompileTests
{
    [Fact]
    public void ActualGeneratorNotEqualTextAuthorizesOneLinkedCode()
    {
        const string expected = "n=1024";
        var generator = PyNativeFunctions.Create("generator", [], [], 0, _ => expected);
        var other = PyNativeFunctions.Create("other", [], [], 0, _ => expected);
        int runs = 0;
        void Body(object scope)
        {
            runs++;
            PyExecUnits.StoreTop(scope,"n",PyExecUnits.OwnedConstant(scope,1024L));
        }
        PyExecUnits.RegisterNamed("generated-origin-test","generated.py",Body);
        object? Make(object actual, object origin, string text) =>
            PyCompiledExecObject.CompileGenerated("@compile-generated-unit",
                ["generated-origin-test",PyOps.BuiltinFunction("compile"),expected,"generated.py","exec",text,actual,origin]);

        Assert.Throws<PyNotImplementedError>(() => Make(other,generator,expected));
        Assert.Throws<PyNotImplementedError>(() => Make(generator,generator,"n=999"));
        Assert.Throws<PyNotImplementedError>(() => Make(generator,PyNone.Instance,expected));
        Assert.Equal(0,runs);
        var a=Assert.IsType<PyCompiledExecObject>(Make(generator,generator,expected));
        var b=Assert.IsType<PyCompiledExecObject>(Make(generator,generator,expected));
        Assert.NotSame(a,b); Assert.Equal(0,runs);
        var g=new PyDict(); var l=new PyDict();
        a.Execute([a,g,l],[]);
        Assert.Equal(1,runs); Assert.False(g.TryGet("n",out _));
        Assert.True(l.TryGet("n",out var result)); Assert.Equal(1024L,result);
    }

#if NATIVE_SOURCE_COMPANION
    [Fact]
    public void PrivateCompanionGuardRequiresBothActualFrozenFunctionIdentities()
    {
        const string text = "value = 1";
        var bridge=PyNativeFunctions.Create("bridge",[],[],0,_=>text);
        var builder=PyNativeFunctions.Create("builder",[],[],0,_=>text);
        var other=PyNativeFunctions.Create("other",[],[],0,_=>text);
        Assert.True(PyCompiledExecObject.SourceCompanionGuard([bridge,bridge,text,new string(text.ToCharArray()),builder,builder]));
        Assert.False(PyCompiledExecObject.SourceCompanionGuard([other,bridge,text,text,builder,builder]));
        Assert.False(PyCompiledExecObject.SourceCompanionGuard([bridge,bridge,text,text,other,builder]));
        Assert.False(PyCompiledExecObject.SourceCompanionGuard([bridge,bridge,text,"other",builder,builder]));
        Assert.False(PyCompiledExecObject.SourceCompanionGuard([bridge,PyNone.Instance,text,text,builder,builder]));
        Assert.False(PyCompiledExecObject.SourceCompanionGuard([bridge,bridge,text,text,builder,PyNone.Instance]));
    }
#endif

    [Fact]
    public void ReplacementReceivesActualSourceAndOriginalThreeArguments()
    {
        object?[]? received=null;
        var result=new PyList();
        var target=PyNativeFunctions.Create("replacement",["source","filename","mode"],[null,null,null],3,
            args=>{received=args;return result;});
        var actualSource=new PyList();
        Assert.Same(result,PyCompiledExecObject.CompileGenerated("@compile-generated-unit-refused",
            ["",target,"expected","filename.py","exec",actualSource,PyNone.Instance,PyNone.Instance]));
        Assert.NotNull(received); Assert.Equal(3,received!.Length);
        Assert.Same(actualSource,received[0]); Assert.Equal("filename.py",received[1]); Assert.Equal("exec",received[2]);
    }
}
#endif
