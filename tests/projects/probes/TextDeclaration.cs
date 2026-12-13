// B 专用：仅声明与身份。没有接收者、描述符、析构或底流所有权。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

internal static class TextDeclaration
{
    internal static readonly object Token = new();
    internal static PyNativeType Root => PyTextStreamIdentity.Type;
    private static readonly PyNativeType Io = new("_IOBase", x =>
        x is PyIOStream or PyStandardStream || PyTextStreamIdentity.Accepts(x));
    private static readonly PyNativeType Text = new("_TextIOBase", x =>
        x is PyIOTextMemory || PyTextStreamIdentity.Accepts(x));

    internal static PyNotImplementedError Deny() =>
        new("text declaration only: no native stream operations");

    internal static bool Native(object? x) =>
        ReferenceEquals(x, Root) || ReferenceEquals(x, Text) || ReferenceEquals(x, Io);

    internal static bool BlockBase(object? x) =>
        Native(x) || ReferenceEquals(x, Token) || x is PyClass { Declaration: true };

    // 元数据必须按身份驻留；内部 _io 实现祖先不能冒充 io 模块的 ABC。
    private sealed record Info(object Parent, PyTuple Bases, PyTuple Mro);
    private static readonly ConditionalWeakTable<object, Info> Cache = new();
    private static Info Describe(object key) => Cache.GetValue(key, static x =>
    {
        object parent = x is PyClass c ? (object?)c.BaseClass ?? Root :
            ReferenceEquals(x, Root) ? Text : ReferenceEquals(x, Text) ? Io :
            ReferenceEquals(x, Io) ? PyBaseObject.Type : throw Deny();
        var chain = new List<object?> { x };
        if (ReferenceEquals(parent, PyBaseObject.Type)) chain.Add(parent);
        else chain.AddRange(Describe(parent).Mro.Items);
        return new(parent, new PyTuple([parent]), new PyTuple(chain.ToArray()));
    });

    internal static bool Subclass(object key, PyNativeType parent)
    {
        foreach (var node in Describe(key).Mro.Items)
        {
            if (ReferenceEquals(node, parent)) return true;
            if (ReferenceEquals(node, Text) && ReferenceEquals(parent, PyNativeType.LookupByName("TextIOBase"))) return true;
            if (ReferenceEquals(node, Io) && ReferenceEquals(parent, PyNativeType.LookupByName("IOBase"))) return true;
        }
        return false;
    }

    internal static object Attribute(object key, string name) => name switch
    {
        "__base__" => Describe(key).Parent,
        "__bases__" => Describe(key).Bases,
        "__mro__" => Describe(key).Mro,
        "__class__" => PyType.Get("type"),
        "__name__" => key is PyClass cls ? cls.Name : ((PyNativeType)key).Name,
        "__qualname__" when key is PyNativeType n => n.Name,
        "__module__" when key is PyNativeType n => n.Module,
        "__module__" or "__qualname__" when key is PyClass c =>
            c.Attributes.TryGetValue(name, out object? entry)
                ? entry as string ?? throw Deny()
                : name == "__module__" ? "__main__" : c.Name,
        _ => throw Deny(),
    };
}
