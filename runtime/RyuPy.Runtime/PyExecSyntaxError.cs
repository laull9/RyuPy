#if NATIVE_EXEC_UNITS
// 仅为静态证实的 ASCII 行末缺失赋值表达式构建固定 3.12 位置；不从诊断文本猜任意 Python 异常。
using System.Globalization;
namespace RyuPy.Runtime;
internal sealed class PyExecSyntaxError : PySyntaxError
{
    private readonly long line, column;
    private readonly string text, filename;
    private PyExecSyntaxError(long line,long column,string text,string filename) : base("invalid syntax")
    {
        this.line=line; this.column=column; this.text=text;this.filename=filename;
        InitializePositionalArguments(["invalid syntax",new PyTuple([filename,line,column,text,line,column+1])]);
    }
    internal static PyExecSyntaxError Create(string token,string source,string filename="<string>")
    {
        if (!int.TryParse(token,NumberStyles.None,CultureInfo.InvariantCulture,out var line)
            || line<1) throw new PyRuntimeError("invalid compiled syntax location");
        string[] lines=source.Split('\n');
        if(line>lines.Length) throw new PyRuntimeError("invalid compiled syntax line");
        string content=lines[line-1]; return new(line,content.Length+1,content+"\n",filename);
    }
    public override string PyMessage => $"invalid syntax ({filename}, line {line})";
    internal object? Location(string name) => name switch {
        "filename"=>filename, "lineno" or "end_lineno"=>line, "offset"=>column,"end_offset"=>column+1,
        "text"=>text, _=>null,
    };
}
#endif
