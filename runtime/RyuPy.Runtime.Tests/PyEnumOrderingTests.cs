// 已完成的真实普通Enum成员排序与普通富比较入口共用原始结果协议；不授其它布局权限。
using System;
using System.Collections.Generic;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyEnumOrderingTests
{
    private static PyClass Make(string name, string root, string? method = null, Func<object?[], object?>? body = null)
    {
        var cls = (PyClass)PyEnum.Create(name, [PyEnum.CreateAttributes()[root]], PyNone.Instance);
        cls.SetAttr("ONE", 1L);
        cls.SetAttr("ALIAS", 1L);
        if (method is not null)
            cls.SetAttr(method, PyNativeFunctions.Create(method, ["self", "other"], [null, null], 2, body!));
        return (PyClass)PyEnum.Finalize(cls, ["ONE", "ALIAS"]);
    }

    [Fact]
    public void RealMemberKeepsRawReflectedResultAndCanonicalIdentity()
    {
        var events = new List<string>();
        var marker = new PyList([42L]);
        PyInstance? left = null, right = null;
        var first = Make("First", "Enum", "__lt__", args =>
        {
            Assert.Same(left, args[0]); Assert.Same(right, args[1]);
            events.Add("left");
            return PyNotImplemented.Instance;
        });
        var second = Make("Second", "Enum", "__gt__", args =>
        {
            Assert.Same(right, args[0]); Assert.Same(left, args[1]);
            events.Add("right");
            return marker;
        });
        left = (PyInstance)PyEnum.GetItem(first, "ONE")!;
        right = (PyInstance)PyEnum.GetItem(second, "ONE")!;
        Assert.Same(left, PyEnum.GetItem(first, "ALIAS"));
        Assert.True(PyEnum.IsPlainOrderingMember(left));
        Assert.True(PyEnum.IsPlainOrderingMember(right));
        Assert.False(PyEnum.IsPlainOrderingMember(new PyInstance(first)));
        Assert.Same(marker, PyOps.CompareValue(PyOps.Lt, left, right));
        Assert.True(PyOps.Compare(PyOps.Lt, left, right));
        Assert.Equal(new[] { "left", "right", "left", "right" }, events);
        Assert.Same(PyOps.TrueObject, PyOps.CompareValue(PyOps.Eq, left, left));
        Assert.Same(PyOps.FalseObject, PyOps.CompareValue(PyOps.Eq, left, right));
        Assert.Equal(PyHash.Of("ONE"), PyHash.Of(left));
        Assert.Equal(4, events.Count);
    }

    [Fact]
    public void UndeclaredOrderingAndMixedSpecialLayoutsDoNotGainAuthority()
    {
        var raw = Make("Raw", "Enum");
        var a = (PyInstance)PyEnum.GetItem(raw, "ONE")!;
        var f = (PyInstance)PyEnum.GetItem(Make("Mask", "Flag"), "ONE")!;
        Assert.False(PyEnum.IsPlainOrderingMember(f));
        Assert.Throws<PyTypeError>(() => PyOps.CompareValue(PyOps.Lt, a, a));
        int calls = 0;
        var custom = Make("Ordered", "Enum", "__lt__", _ => { calls++; return new PyList(); });
        var b = (PyInstance)PyEnum.GetItem(custom, "ONE")!;
        Assert.Throws<PyNotImplementedError>(() => PyOps.CompareValue(PyOps.Lt, b, f));
        Assert.Throws<PyNotImplementedError>(() => PyOps.CompareValue(PyOps.Lt, b, new PySlice(null, null, null)));
        Assert.Throws<PyNotImplementedError>(() => PyOps.Compare(PyOps.Lt, b, new PySlice(null, null, null)));
        Assert.Equal(0, calls);
        Assert.Throws<PyNotImplementedError>(() => custom.SetAttr("__lt__", PyNone.Instance));
        Assert.False(PyOps.Compare(PyOps.Lt, b, a));
        Assert.Equal(1, calls);
    }
}
