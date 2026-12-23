// pathlib 的普通 Windows 锚点和规范字符串，只操作字符；不会打开文件或解析 ..、链接。
using System;
using System.Linq;

namespace RyuPy.Runtime;

internal readonly record struct PyWindowsPathPrefix(string Drive, string Root, int TailAt)
{
    internal string Anchor => Drive + Root;

    // 入参采用反斜杠分隔。普通UNC须含两个分量，设备命名空间不在合同内。
    internal static PyWindowsPathPrefix Read(string path)
    {
        if (path.StartsWith(@"\\", StringComparison.Ordinal))
        {
            if (path.StartsWith(@"\\?\", StringComparison.Ordinal) || path.StartsWith(@"\\.\", StringComparison.Ordinal))
                throw new PyNotImplementedError("Windows device namespace paths are not supported yet");
            int server = path.IndexOf('\\', 2);
            if (server <= 2 || server + 1 >= path.Length || path[server + 1] == '\\')
                throw new PyNotImplementedError("incomplete Windows UNC roots are not supported yet");
            int end = path.IndexOf('\\', server + 1);
            end = end < 0 ? path.Length : end;
            return new(path[..end], @"\", end);
        }
        int drive = path.Length >= 2 && path[1] == ':' ? 2 : 0;
        if (drive != 0 && !char.IsAsciiLetter(path[0]))
            throw new PyNotImplementedError("non-letter Windows drive prefixes are not supported yet");
        bool rooted = path.Length > drive && path[drive] == '\\';
        return new(path[..drive], rooted ? @"\" : "", drive + (rooted ? 1 : 0));
    }

    internal static string Clean(string value)
    {
        string path = value.Replace('/', '\\');
        var prefix = Read(path);
        string parts = string.Join('\\', path[prefix.TailAt..].Split('\\')
            .Where(part => part.Length > 0 && part != "."));
        string normalized = prefix.Anchor + parts;
        return normalized.Length == 0 ? "." : normalized;
    }
}
