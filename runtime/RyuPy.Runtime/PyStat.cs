// stat 的数值域：只解释已取得的 mode，不执行文件系统访问，也不把未知文件类型当成普通文件。
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace RyuPy.Runtime;

internal static class PyStat
{
    private const long KindMask = 0xF000, Permissions = 0xFFF;
    private const long Fifo = 0x1000, Character = 0x2000, Directory = 0x4000, Block = 0x6000;
    private const long Regular = 0x8000, Link = 0xA000, Socket = 0xC000, Whiteout = 0xE000;

    internal static void Register()
    {
        string rid = RuntimeInformation.RuntimeIdentifier;
        if (rid is not ("linux-x64" or "osx-arm64" or "win-x64")) return;
        var attributes = new Lazy<Dictionary<string, object?>>(() => Create(rid));
        PyModules.RegisterNativeLazy("stat", "", "", () => { },
            name => attributes.Value.TryGetValue(name, out var value) ? value
                : throw new PyAttributeError($"module 'stat' has no attribute '{name}'"),
            (_, name, value) => attributes.Value[name] = value);
    }

    internal static Dictionary<string, object?> Create(string rid)
    {
        if (rid is not ("linux-x64" or "osx-arm64" or "win-x64"))
            throw new PlatformNotSupportedException(rid);
        bool darwin = rid == "osx-arm64", windows = rid == "win-x64";
        var attrs = new Dictionary<string, object?>(StringComparer.Ordinal)
        {
            ["ST_MODE"] = 0L, ["ST_INO"] = 1L, ["ST_DEV"] = 2L, ["ST_NLINK"] = 3L,
            ["ST_UID"] = 4L, ["ST_GID"] = 5L, ["ST_SIZE"] = 6L, ["ST_ATIME"] = 7L,
            ["ST_MTIME"] = 8L, ["ST_CTIME"] = 9L,
            ["S_ISUID"] = 0x800L, ["S_ISGID"] = 0x400L, ["S_ENFMT"] = 0x400L, ["S_ISVTX"] = 0x200L,
            ["S_IREAD"] = 0x100L, ["S_IWRITE"] = 0x80L, ["S_IEXEC"] = 0x40L,
            ["S_IRWXU"] = 0x1C0L, ["S_IRUSR"] = 0x100L, ["S_IWUSR"] = 0x80L, ["S_IXUSR"] = 0x40L,
            ["S_IRWXG"] = 0x38L, ["S_IRGRP"] = 0x20L, ["S_IWGRP"] = 0x10L, ["S_IXGRP"] = 8L,
            ["S_IRWXO"] = 7L, ["S_IROTH"] = 4L, ["S_IWOTH"] = 2L, ["S_IXOTH"] = 1L,
            ["UF_NODUMP"] = 1L, ["UF_IMMUTABLE"] = 2L, ["UF_APPEND"] = 4L, ["UF_OPAQUE"] = 8L,
            ["UF_NOUNLINK"] = 16L, ["UF_COMPRESSED"] = 32L, ["UF_HIDDEN"] = 0x8000L,
            ["SF_ARCHIVED"] = 0x10000L, ["SF_IMMUTABLE"] = 0x20000L, ["SF_APPEND"] = 0x40000L,
            ["SF_NOUNLINK"] = 0x100000L, ["SF_SNAPSHOT"] = 0x200000L,
            // CPython 的 stat.py 即使在非 Windows 上也公开这些数值；重解析标签则仅在 Windows 上公开。
            ["FILE_ATTRIBUTE_READONLY"] = 1L, ["FILE_ATTRIBUTE_HIDDEN"] = 2L,
            ["FILE_ATTRIBUTE_SYSTEM"] = 4L, ["FILE_ATTRIBUTE_DIRECTORY"] = 16L,
            ["FILE_ATTRIBUTE_ARCHIVE"] = 32L, ["FILE_ATTRIBUTE_DEVICE"] = 64L,
            ["FILE_ATTRIBUTE_NORMAL"] = 128L, ["FILE_ATTRIBUTE_TEMPORARY"] = 256L,
            ["FILE_ATTRIBUTE_SPARSE_FILE"] = 512L, ["FILE_ATTRIBUTE_REPARSE_POINT"] = 1024L,
            ["FILE_ATTRIBUTE_COMPRESSED"] = 2048L, ["FILE_ATTRIBUTE_OFFLINE"] = 4096L,
            ["FILE_ATTRIBUTE_NOT_CONTENT_INDEXED"] = 8192L, ["FILE_ATTRIBUTE_ENCRYPTED"] = 16384L,
            ["FILE_ATTRIBUTE_INTEGRITY_STREAM"] = 32768L, ["FILE_ATTRIBUTE_VIRTUAL"] = 65536L,
            ["FILE_ATTRIBUTE_NO_SCRUB_DATA"] = 131072L,
        };
        if (windows)
        {
            attrs["IO_REPARSE_TAG_SYMLINK"] = 0xA000000CL;
            attrs["IO_REPARSE_TAG_MOUNT_POINT"] = 0xA0000003L;
            attrs["IO_REPARSE_TAG_APPEXECLINK"] = 0x8000001BL;
        }

        // 对齐 _stat 的单一位置参数。拒绝 __index__ 代理，不执行用户转换或触碰真实路径。
        void Add(string name, Func<long, object> body)
        {
            attrs[name] = new PyFunction(name, PySignature.Create(name, ["mode"], ["posonly"], ["0"]),
                (_, args, names, _) =>
                {
                    if (names.Length != 0) throw Own(new PyTypeError($"_stat.{name}() takes no keyword arguments"));
                    if (args.Length != 1)
                        throw Own(new PyTypeError($"_stat.{name}() takes exactly one argument ({args.Length} given)"));
                    return body(Mode(args[0], windows, darwin));
                }, [null], false);
        }
        void Kind(string name, long code)
        {
            attrs[name == "FIFO" ? "S_IFIFO" : "S_IF" + name] = code;
            // 值为零表示该 ABI 未定义此类型，不匹配 mode == 0。不要读可能已被用户改写的模块常量。
            Add("S_IS" + name, mode => code != 0 && (mode & KindMask) == code);
        }
        Kind("DIR", Directory); Kind("REG", Regular); Kind("LNK", Link); Kind("SOCK", Socket);
        Kind("CHR", Character); Kind("BLK", Block); Kind("FIFO", Fifo);
        Kind("DOOR", 0); Kind("PORT", 0); Kind("WHT", darwin ? Whiteout : 0);
        Add("S_IFMT", mode => mode & KindMask);
        Add("S_IMODE", mode => mode & Permissions);
        Add("filemode", mode => FileMode(mode, darwin));
        return attrs;
    }

    // CPython 3.12.13 Modules/_stat.c：先转 C unsigned long，再检查 mode_t，不静默截断。
    private static long Mode(object? value, bool windows, bool darwin)
    {
        if (!PyInt.IsInt(value)) throw Own(new PyTypeError("an integer is required"));
        long limit = windows || darwin ? ushort.MaxValue : uint.MaxValue;
        if (PyInt.TryI64(value!, out long small) && small >= 0 && small <= limit) return small;
        var number = PyInt.ToBigInteger(value!);
        if (number.Sign < 0) throw Own(new PyOverflowError("can't convert negative value to unsigned int"));
        if (number > (windows ? uint.MaxValue : ulong.MaxValue))
            throw Own(new PyOverflowError("Python int too large to convert to C unsigned long"));
        if (number > limit) throw Own(new PyOverflowError("mode out of range"));
        return (long)number;
    }

    private static string FileMode(long mode, bool darwin)
    {
        Span<char> text = stackalloc char[10];
        text[0] = (mode & KindMask) switch
        {
            Regular => '-', Directory => 'd', Link => 'l', Block => 'b', Character => 'c',
            Fifo => 'p', Socket => 's', Whiteout when darwin => 'w', _ => '?',
        };
        for (int i = 0; i < 3; i++)
        {
            int at = 1 + 3 * i;
            long bits = mode >> (6 - 3 * i);
            text[at] = (bits & 4) != 0 ? 'r' : '-';
            text[at + 1] = (bits & 2) != 0 ? 'w' : '-';
            bool special = (mode & (0x800 >> i)) != 0, executable = (bits & 1) != 0;
            text[at + 2] = !special ? (executable ? 'x' : '-')
                : i == 2 ? (executable ? 't' : 'T') : (executable ? 's' : 'S');
        }
        return new string(text);
    }

    private static T Own<T>(T error) where T : PyBaseException => (T)PyErrors.PrepareRaise(error);
}
