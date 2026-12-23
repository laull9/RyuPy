// 直接覆盖公开定参和带关键字 PIC 入口：正好接收者相同不足以证明 getter 的下一次结果不变。
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyPicBoundValueCacheTests
{
    private static PyFunction Fn(string name, PyCall body) =>
        new(name, PySignature.Create(name, ["self"], ["pos"], ["0"]), body, []);

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void BoundResultDoesNotCertifyAReusableClassDescriptor(bool general)
    {
        PyClass owner = (PyClass)PyOps.MakeClass("Source", [], null);
        PyClass host = (PyClass)PyOps.MakeClass("Client", [], null);
        var service = new PyInstance(owner);
        var x = new PyInstance(host);
        var y = new PyInstance(host);
        int getterCalls = 0;
        PyFunction actual = Fn("actual", (_, a, _, _) => a[0]);
        owner.SetAttr("read", actual);
        host.SetAttr("read", actual);
        object? bound = PyObject.GetAttr(service, "read");
        host.SetAttr("call", new PyProperty(Fn("acquire", (_, a, _, _) =>
        {
            getterCalls++;
            if (getterCalls == 2) throw new PyValueError("failed lookup");
            return getterCalls == 1 ? PyObject.GetAttr(a[0], "read") : bound;
        })));
        int site = general ? 1461 : 1460;
        object? Invoke(PyInstance item) => general
            ? PyPic.CallMethod(site, item, "call", [], ["flag"], [true])
            : PyPic.CallMethod0(site, item, "call");
        Assert.Same(x, Invoke(x));
        Assert.Throws<PyValueError>(() => Invoke(y));
        Assert.Same(service, Invoke(x));
        Assert.Same(service, Invoke(y));
        Assert.Equal(4, getterCalls);
        host.SetAttr("call", bound);
        Assert.Same(service, Invoke(y)); Assert.Same(service, Invoke(x));
        host.SetAttr("call", actual);
        Assert.Same(x, Invoke(x)); Assert.Same(y, Invoke(y));
        PyObject.SetAttr(x, "call", bound);
        Assert.Same(service, Invoke(x)); Assert.Same(y, Invoke(y));
        PyObject.DelAttr(x, "call");
        Assert.Same(x, Invoke(x));
    }
}
