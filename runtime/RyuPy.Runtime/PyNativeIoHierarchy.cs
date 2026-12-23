// Python I/O 的物理基类和 ABC 虚拟注册是两个关系；只用实际驻留类型，不按名字猜测。
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal static class PyNativeIoHierarchy
{
    private static bool Text(object? value) => value is PyIOTextMemory || PyTextStreamIdentity.Accepts(value);
    private static bool Buffered(object? value) => value is PyIOBinary binary && binary.TypeName != "FileIO";
    private static bool Io(object? value) => value is PyIOStream or PyStandardStream || PyTextStreamIdentity.Accepts(value);

    private static readonly PyNativeType PhysicalIo = new("_IOBase", "_io", null, Io);
    private static readonly PyNativeType PhysicalText = new("_TextIOBase", "_io", null, Text);
    private static readonly PyNativeType PhysicalBuffered = new("_BufferedIOBase", "_io", null, Buffered);
    internal static readonly PyNativeType IoBase = new("IOBase", "io", null, Io);
    internal static readonly PyNativeType TextBase = new("TextIOBase", "io", null, Text);
    internal static readonly PyNativeType BufferedBase = new("BufferedIOBase", "io", null, Buffered);
    internal static readonly PyNativeType StringIo = new("StringIO", "_io", PyIO.CreateStringIO, value => value is PyIOTextMemory);
    internal static readonly PyNativeType BytesIo = new("BytesIO", "_io", PyIO.CreateBytesIO, value => value is PyIOBinary binary && binary.TypeName == "BytesIO");
    internal static readonly PyNativeType Wrapper = PyTextStreamIdentity.Type;

    static PyNativeIoHierarchy()
    {
        var obj = PyBaseObject.Type;
        PhysicalIo.ConfigureExactHierarchy([obj], [PhysicalIo, obj], []);
        PhysicalText.ConfigureExactHierarchy([PhysicalIo], [PhysicalText, PhysicalIo, obj], []);
        PhysicalBuffered.ConfigureExactHierarchy([PhysicalIo], [PhysicalBuffered, PhysicalIo, obj], []);
        IoBase.ConfigureExactHierarchy([PhysicalIo], [IoBase, PhysicalIo, obj], []);
        TextBase.ConfigureExactHierarchy([PhysicalText, IoBase], [TextBase, PhysicalText, IoBase, PhysicalIo, obj], []);
        BufferedBase.ConfigureExactHierarchy([PhysicalBuffered, IoBase], [BufferedBase, PhysicalBuffered, IoBase, PhysicalIo, obj], []);
        StringIo.ConfigureExactHierarchy([PhysicalText], [StringIo, PhysicalText, PhysicalIo, obj], [TextBase, IoBase]);
        BytesIo.ConfigureExactHierarchy([PhysicalBuffered], [BytesIo, PhysicalBuffered, PhysicalIo, obj], [BufferedBase, IoBase]);
        Wrapper.ConfigureExactHierarchy([PhysicalText], [Wrapper, PhysicalText, PhysicalIo, obj], [TextBase, IoBase]);
    }

    internal static Dictionary<string, object?> Attributes() => new()
    {
        ["StringIO"] = StringIo, ["BytesIO"] = BytesIo, ["IOBase"] = IoBase,
        ["TextIOBase"] = TextBase, ["BufferedIOBase"] = BufferedBase, ["TextIOWrapper"] = Wrapper,
    };

    // 尚无原生根描述符的调用合同时，明确拒绝，不能回退为普通object的分配槽。
    internal static bool IsWrapperDescriptor(string name) => name is
        "__new__" or "__init__" or "__del__" or "__enter__" or "__exit__" or "__iter__" or "__next__"
        or "__getattribute__" or "__setattr__" or "__delattr__" or "__hash__" or "__repr__" or "__str__"
        or "__reduce__" or "__reduce_ex__" or "__getstate__" or "encoding" or "errors" or "buffer" or "closed"
        or "newlines" or "line_buffering" or "write_through" or "read" or "write" or "flush" or "close" or "detach"
        or "seek" or "tell" or "seekable" or "readable" or "writable" or "isatty" or "reconfigure" or "truncate"
        or "readline" or "readlines" or "writelines" or "fileno" or "name" or "mode" or "_CHUNK_SIZE"
        or "_checkClosed" or "_checkReadable" or "_checkSeekable" or "_checkWritable" or "_finalizing";
}
