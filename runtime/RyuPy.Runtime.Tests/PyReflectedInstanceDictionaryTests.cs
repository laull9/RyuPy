// 已选普通类必须从实例首次写入开始只有一个权威字典；旧类和固定槽不能借公开ABI迁移。
using System.Linq;
using Xunit;
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyReflectedInstanceDictionaryTests
{
    private static PyClass Make(string name, PyClass? parent=null)=>
        (PyClass)PyOps.MakeClass(name,parent is null?[]:[parent],null);
    private static PyInstance Create(PyClass cls)=>Assert.IsType<PyInstance>(cls.Invoke([],[],[]));
    private static PyDict Dictionary(PyInstance value)=>Assert.IsType<PyDict>(PyObject.GetAttr(value,"__dict__"));
    private static object? Vars(object? value)=>PyOps.CallValue(PyOps.BuiltinFunction("vars"),[value],[],[]);

    [Fact]
    public void DifferentInstancesKeepRealInsertionOrderAndNoArrayMirror()
    {
        var cls=Make("Reflected");PyOps.FinalizeReflectedOrdinaryClass(cls);
        var first=Create(cls);var second=Create(cls);
        PyObject.SetAttr(first,"a",1L);PyObject.SetAttr(first,"b",2L);
        PyObject.SetAttr(second,"b",3L);PyObject.SetAttr(second,"a",4L);
        var a=Dictionary(first);var b=Dictionary(second);
        Assert.Same(a,Vars(first));Assert.Same(b,Vars(second));Assert.NotSame(a,b);
        Assert.Equal(new[]{"a","b"},a.Keys.Cast<string>());
        Assert.Equal(new[]{"b","a"},b.Keys.Cast<string>());
        a.Set("a",7L);Assert.Equal(7L,PyObject.GetAttr(first,"a"));
        PyObject.SetAttr(first,"a",9L);Assert.Equal(9L,a.Get("a"));
        PyObject.DelAttr(first,"b");Assert.False(a.Contains("b"));
        Assert.Equal(0,cls.InstanceSlotCount);
        Assert.Equal(new[]{"a"},cls.AssignedInstanceNames(first));
        var replacement=new PyDict();replacement.Set("new",8L);
        PyObject.SetAttr(first,"__dict__",replacement);
        Assert.Same(replacement,Dictionary(first));Assert.Equal(8L,PyObject.GetAttr(first,"new"));
        Assert.Throws<PyAttributeError>(()=>PyObject.GetAttr(first,"a"));
        PyObject.DelAttr(first,"__dict__");
        Assert.NotSame(replacement,Dictionary(first));Assert.Equal(8L,replacement.Get("new"));
        Assert.Equal(9L,a.Get("a"));
    }

    [Fact]
    public void ActualOldClassAndSlotsCannotBeRetroactivelySelected()
    {
        var old=Make("Old");PyOps.FinalizeOrdinaryClass(old);
        var value=Create(old);PyObject.SetAttr(value,"ordinary",7L);
        Assert.Throws<PyNotImplementedError>(()=>PyOps.FinalizeReflectedOrdinaryClass(old));
        Assert.Throws<PyAttributeError>(()=>PyObject.GetAttr(value,"__dict__"));
        Assert.Equal(7L,PyObject.GetAttr(value,"ordinary"));Assert.True(old.InstanceSlotCount>0);
        var slot=Make("Slots");slot.SetAttr("__slots__",new PyTuple([]));
        Assert.Throws<PyNotImplementedError>(()=>PyOps.FinalizeReflectedOrdinaryClass(slot));
        PyOps.FinalizeOrdinaryClass(slot);
        Assert.Throws<PyTypeError>(()=>Vars(Create(slot)));
    }
}
