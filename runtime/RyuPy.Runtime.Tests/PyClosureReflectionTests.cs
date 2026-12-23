// 公开Python cell只是同一实际Env槽的冷包装；同时验证身份、空槽、真实源签名与伪造防线。
using Xunit;
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyClosureReflectionTests
{
    private static PySignature Signature(string name, string[] captures)
    {
        var signature=PySignature.Create(name,[],[],[]);
        object code=PyTraceback.CreateLegacyCodeSourceV1("unit","unit.py",_=>throw new PyAttributeError("missing"));
        PyOps.FunctionDefinitionWithSource(signature,name,1,code);
        if(captures.Length>0)PyOps.FunctionClosureLayout(signature,captures);
        return signature;
    }
    [Fact]
    public void ActualCellsShareIdentityAndValueAcrossFunctionsWithoutReorderingEnv()
    {
        object?[] a=["A"],z=["Z"];
        var first=new PyFunction("first",Signature("first",["z","a"]),(_,_,_,_)=>null,[],
            env:[z,a]);
        var second=new PyFunction("second",Signature("second",["a"]),(_,_,_,_)=>null,[],
            env:[a]);
        var visible=Assert.IsType<PyTuple>(PyObject.GetAttr(first,"__closure__"));
        var peer=Assert.IsType<PyTuple>(PyObject.GetAttr(second,"__closure__"));
        Assert.Same(visible,PyObject.GetAttr(first,"__closure__"));
        Assert.Same(visible.Items[0],peer.Items[0]);
        Assert.Equal("A",PyObject.GetAttr(visible.Items[0],"cell_contents"));
        Assert.Equal("Z",PyObject.GetAttr(visible.Items[1],"cell_contents"));
        PyObject.SetAttr(visible.Items[0],"cell_contents","changed");
        Assert.Equal("changed",PyOps.CellGetFree(first.Env!,1,"a"));
        PyObject.DelAttr(peer.Items[0],"cell_contents");
        Assert.Throws<PyValueError>(()=>PyObject.GetAttr(peer.Items[0],"cell_contents"));
        Assert.Throws<PyNameError>(()=>PyOps.CellGetFree(second.Env!,0,"a"));
        PyObject.SetAttr(visible.Items[0],"cell_contents",PyNone.Instance);
        Assert.Same(PyNone.Instance,PyOps.CellGetFree(first.Env!,1,"a"));
        var dictionary=Assert.IsType<PyDict>(PyObject.GetAttr(first,"__dict__"));
        dictionary.Set("__closure__",1L);
        Assert.Same(visible,PyObject.GetAttr(first,"__closure__"));
        Assert.Throws<PyAttributeError>(()=>PyObject.SetAttr(first,"__closure__",PyNone.Instance));
        Assert.Throws<PyAttributeError>(()=>PyObject.DelAttr(first,"__closure__"));
        Assert.Throws<PyTypeError>(()=>PyHash.Of(visible.Items[0]));
    }
    [Fact]
    public void UnverifiedEnvironmentAndIncorrectArityCannotExposeCells()
    {
        var unregistered=PySignature.Create("bad",[],[],[]);
        Assert.Throws<PyRuntimeError>(()=>PyOps.FunctionClosureLayout(unregistered,["fake"]));
        var old=new PyFunction("old",Signature("old",[]),(_,_,_,_)=>null,[],env:[new object?[]{7L}]);
        Assert.Throws<PyNotImplementedError>(()=>PyObject.GetAttr(old,"__closure__"));
        var bad=new PyFunction("bad",Signature("bad",["x"]),(_,_,_,_)=>null,[],env:[]);
        Assert.Throws<PyRuntimeError>(()=>PyObject.GetAttr(bad,"__closure__"));
        var plain=new PyFunction("plain",Signature("plain",[]),(_,_,_,_)=>null,[]);
        Assert.Same(PyNone.Instance,PyObject.GetAttr(plain,"__closure__"));
    }
}
