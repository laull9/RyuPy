using System;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyFloatInfoTests
{
    [Fact]
    public void Binary64ValuesAndSequenceShareObjects()
    {
        PyFloatInfo info = PyFloatInfo.Instance;
        Assert.Same(info, PyFloatInfo.Instance);
        string[] names = ["max", "max_exp", "max_10_exp", "min", "min_exp", "min_10_exp",
            "dig", "mant_dig", "epsilon", "radix", "rounds"];
        object?[] values = [double.MaxValue, 1024L, 308L, Math.ScaleB(1.0, -1022), -1021L, -307L,
            15L, 53L, Math.ScaleB(1.0, -52), 2L, 1L];
        Assert.Equal(values, PyOps.ToSequence(info));
        Assert.Equal(0x0010000000000000L, BitConverter.DoubleToInt64Bits(Assert.IsType<double>(info.GetAttr("min"))));
        Assert.Equal(0x3CB0000000000000L, BitConverter.DoubleToInt64Bits(Assert.IsType<double>(info.GetAttr("epsilon"))));
        for (int i = 0; i < names.Length; i++)
        {
            object? field = info.GetAttr(names[i]);
            Assert.Equal(values[i], field);
            Assert.Same(field, info.GetAttr(names[i]));
            Assert.Same(field, PyOps.GetItem(info, (long)i));
            Assert.Same(field, PyOps.GetItem(info, (long)i - names.Length));
            Assert.Throws<PyAttributeError>(() => info.SetAttr(names[i], 0L));
            Assert.Throws<PyAttributeError>(() => info.DelAttr(names[i]));
        }
        Assert.Throws<PyAttributeError>(() => info.GetAttr("not_a_field"));
        Assert.Throws<PyAttributeError>(() => info.SetAttr("not_a_field", 0L));
        Assert.Throws<PyAttributeError>(() => info.DelAttr("not_a_field"));
        Assert.Throws<PyIndexError>(() => PyOps.GetItem(info, 11L));
        Assert.Throws<PyIndexError>(() => PyOps.GetItem(info, -12L));
        Assert.Throws<PyTypeError>(() => PyOps.GetItem(info, "max"));
        Assert.True(PyOps.Contains(info, 53L));
        Assert.False(PyOps.Contains(info, 999L));
        Assert.Equal(1L, PyOps.CallValue(info.GetAttr("count"), [53L], [], []));
        Assert.Equal(8L, PyOps.CallValue(info.GetAttr("index"), [info.GetAttr("epsilon")], [], []));
        Assert.Throws<PyValueError>(() => PyOps.CallValue(info.GetAttr("index"), [999L], [], []));
        Assert.Equal(values, PyOps.ToSequence(info));

        var tuple = new PyTuple(values);
        Assert.True(PyHash.Equal(info, tuple));
        Assert.True(PyHash.Equal(tuple, info));
        Assert.Equal(PyHash.Of(tuple), PyHash.Of(info));
        Assert.True(PyOps.Compare(PyOps.Gt, info, new PyTuple(values[..^1])));
        Assert.Throws<PyTypeError>(() => PyOps.Compare(PyOps.Lt, info, new PyList([1L])));
        Assert.Throws<PyTypeError>(() => PyOps.Compare(PyOps.Lt, new PyList([1L]), info));
    }

    [Fact]
    public void NativeTypeHasOwnIdentityAndExistingTupleAncestor()
    {
        var info = PyFloatInfo.Instance;
        var type = Assert.IsType<PyNativeType>(PyObject.TypeOf(info));
        Assert.Same(type, info.GetAttr("__class__"));
        Assert.Same(type, PyNativeType.LookupByName("float_info"));
        Assert.Equal("float_info", type.Name);
        Assert.Equal("sys", type.Module);
        Assert.True(type.Accepts(info));
        Assert.False(type.Accepts(new PyTuple([])));
        Assert.True(type.IsSubclassOfBuiltin("tuple"));
        Assert.Same(PyType.Get("tuple"), type.GetAttr("__base__"));
        Assert.Equal(new object?[] { PyType.Get("tuple") }, Assert.IsType<PyTuple>(type.GetAttr("__bases__")).Items);
        Assert.Equal(new object?[] { type, PyType.Get("tuple"), PyBaseObject.Type },
            Assert.IsType<PyTuple>(type.GetAttr("__mro__")).Items);
        Assert.Same(PyType.Get("type"), PyObject.TypeOf(type));
        foreach (string key in new[] { "n_fields", "n_sequence_fields", "n_unnamed_fields" })
        {
            long expected = key == "n_unnamed_fields" ? 0L : 11L;
            Assert.Equal(expected, type.GetAttr(key));
            Assert.Equal(expected, info.GetAttr(key));
        }
        Assert.StartsWith("sys.float_info(max=", info.PythonRepr());
        Assert.EndsWith(", radix=2, rounds=1)", info.PythonRepr());
        Assert.Equal(info.PythonRepr(), info.PythonStr());
        // 本切片不开放描述符或任意 struct-sequence 构造，不伪造类级字段。
        Assert.Throws<PyAttributeError>(() => type.GetAttr("max"));
        Assert.Throws<PyNotImplementedError>(() => type.Invoke([new PyTuple([])], [], []));
    }
}
