// 未认证的调用者不能用实际普通类/容器值绕开类体来源证明。
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyLinkedContainerCaptureTests
{
    [Fact]
    public void NoContainerCaptureOutsideTheRealPendingLinkedClassAndOwner()
    {
        var cls=(PyClass)PyOps.MakeClass("Pair",[],null);
        const string error="linked class source binding requires a plain native value in the current class body";
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>PyOps.CaptureLinkedNamespaceValue(cls,"key")).Message);
        PyOps.FinalizeOrdinaryClass(cls);
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>PyOps.CaptureLinkedNamespaceValue(cls,"key")).Message);
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>PyOps.CaptureLinkedNamespaceValue(new PyList(),"key")).Message);
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>PyOps.CaptureLinkedNamespaceValue(cls,"")).Message);
    }
}
