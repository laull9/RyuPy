// 仅归一既有文本流；不按后缀、可写模块属性或第三方自报的类型名授权。
// 不新增 Python 构造器、继承或析构协议。关闭不改变对象身份。
namespace RyuPy.Runtime;

internal static class PyTextStreamIdentity
{
    internal static bool Accepts(object? value) =>
#if NATIVE_UTF8_BUFFER
        value is PyUtf8Buffer ||
#endif
        value is PyStandardStream or PyIOTextFile or PyGzipFile { IsText: true };

    internal static readonly PyNativeType Type =
        new("TextIOWrapper", "_io",
#if NATIVE_UTF8_BUFFER
            PyUtf8Buffer.Create,
#else
            null,
#endif
            Accepts, "TextIOBase", "IOBase");
}
