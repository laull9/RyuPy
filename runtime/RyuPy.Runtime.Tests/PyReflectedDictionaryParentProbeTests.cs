// 只读旧 runtime 物理测试：证明真实父类写入后的已有实例/重新构造均实际经过版本失效，记录纯布局失配洞。
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyReflectedDictionaryParentProbeTests
{
    [Fact]
    public void CurrentRuntimeRevalidatesLexicalFamilyButNotThePureDictionaryWitness()
    {
        var root=(PyClass)PyOps.MakeClass("Root",[],null);
        root.SetAttr("read",PyNativeFunctions.Create("read",["self"],[null],1,a=>PyObject.GetAttr(a[0],"value")));
        PyOps.FinalizeReflectedOrdinaryClass(root);
        var plain=(PyClass)PyOps.MakeClass("Plain",[],null);
        PyOps.FinalizeOrdinaryClass(plain);
        var child=(PyClass)PyOps.PrepareOrdinaryMiClass("Combined",[root,plain]);
        PyOps.FinalizeOrdinaryClass(child);
        Assert.True(child.VerifyReflectedDictionaryOnlyLayout());
        // 模拟已通过实际发布验证后的保护位；旧运行时仍未消费该位的父类版本失配。
        root.ProtectLinkedReflectedDictionaryLayout();
        child.ProtectLinkedReflectedDictionaryLayout();
        var old=Assert.IsType<PyInstance>(child.Invoke([],[],[]));
        PyObject.SetAttr(old,"value",11L);
        var dict=PyObject.GetAttr(old,"__dict__");
        Assert.Equal(11L,PyPic.GetAttr(510,old,"value"));
        Assert.Equal(11L,PyPic.CallMethod0(511,old,"read"));
        long before=PyClass.GlobalVersion;
        plain.SetAttr("__getattribute__",PyNone.Instance);
        Assert.NotEqual(before,PyClass.GlobalVersion);
        Assert.Throws<PyNotImplementedError>(()=>PyObject.GetAttr(old,"value"));
        Assert.Throws<PyNotImplementedError>(()=>PyPic.GetAttr(510,old,"value"));
        Assert.Throws<PyNotImplementedError>(()=>PyPic.CallMethod0(511,old,"read"));
        Assert.Throws<PyNotImplementedError>(()=>child.Invoke([],[],[]));
        Assert.True(plain.DeleteAttr("__getattribute__"));
        Assert.Equal(11L,PyPic.CallMethod0(511,old,"read"));
        Assert.Same(dict,PyObject.GetAttr(old,"__dict__"));

        // 旧 family 门允许普通 __dict__ 同名项；新 frozen dictionary-only 判断已失效但旧冷门未消费它。
        before=PyClass.GlobalVersion;
        plain.SetAttr("__dict__",9L);
        Assert.NotEqual(before,PyClass.GlobalVersion);
        Assert.False(child.VerifyReflectedDictionaryOnlyLayout());
        Assert.Equal(11L,PyObject.GetAttr(old,"value"));
        Assert.Equal(11L,PyPic.GetAttr(510,old,"value"));
        Assert.Equal(11L,PyPic.CallMethod0(511,old,"read"));
        var fresh=Assert.IsType<PyInstance>(child.Invoke([],[],[]));
        PyObject.SetAttr(fresh,"value",13L);
        Assert.Equal(13L,PyPic.CallMethod0(511,fresh,"read"));
        Assert.True(plain.DeleteAttr("__dict__"));
        Assert.True(child.VerifyReflectedDictionaryOnlyLayout());
        Assert.Same(dict,PyObject.GetAttr(old,"__dict__"));
        plain.SetAttr("label","ordinary");
        Assert.Equal("ordinary",PyObject.GetAttr(old,"label"));
        Assert.Equal(11L,PyPic.CallMethod0(511,old,"read"));
    }
}
