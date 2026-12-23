// 固定 Linux x86-64 ABI，不走会吞掉 EPIPE 的 ConsoleStream。只借用宿主给定的双管道。
#if NATIVE_PROCESS_PIPES_V1
using System;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace RyuPy.Runtime;

internal sealed partial class LinuxPipeEndpoint(PyProcessPipes owner, SafeFileHandle handle, int fd)
{
    [StructLayout(LayoutKind.Explicit, Size = 144)]
    private struct Stat
    {
        [FieldOffset(0)] internal ulong Device;
        [FieldOffset(8)] internal ulong Inode;
        [FieldOffset(24)] internal uint Mode;
    }
    [StructLayout(LayoutKind.Explicit, Size = 120)]
    private struct FileSystem
    {
        [FieldOffset(0)] internal long Kind;
    }
    [LibraryImport("libc", EntryPoint = "fstat")]
    private static partial int FStat(int fd, out Stat result);
    [LibraryImport("libc", EntryPoint = "fstatfs")]
    private static partial int FStatFs(int fd, out FileSystem result);
    [LibraryImport("libc", EntryPoint = "fcntl")]
    private static partial int GetFlags(int fd, int command, int arg);
    [LibraryImport("libc", EntryPoint = "write", SetLastError = true)]
    private static unsafe partial nint WriteNative(int fd, byte* start, nuint count);

    internal (ulong, ulong) Identity { get; private set; }
    internal void Check() => owner.Verify();

    internal void Validate(bool first)
    {
        const int GetFileFlags = 3, AccessMode = 3, WriteOnly = 1, NonBlock = 0x800, Direct = 0x4000;
        const long PipeFs = 0x50495045;
        if (handle.IsInvalid || handle.IsClosed || handle.DangerousGetHandle() != (IntPtr)fd
            || (GetFlags(fd, GetFileFlags, 0) & (AccessMode | NonBlock | Direct)) != WriteOnly
            || FStat(fd, out Stat info) != 0 || (info.Mode & 0xf000) != 0x1000
            || FStatFs(fd, out FileSystem fs) != 0 || fs.Kind != PipeFs
            || (!first && Identity != (info.Device, info.Inode)))
            throw new InvalidOperationException("blocking anonymous write pipe required");
        if (first) Identity = (info.Device, info.Inode);
    }

    // 只有把二进制缓冲区提交给系统时才再次核验底层；不在每个 print 片段执行 fstat。
    internal unsafe int WriteSome(ReadOnlySpan<byte> bytes)
    {
        Check();
        Validate(false);
        fixed (byte* data = bytes)
        {
            while (true)
            {
                nint n = WriteNative(fd, data, (nuint)bytes.Length);
                if (n > 0) return checked((int)n);
                int code = n < 0 ? Marshal.GetLastPInvokeError() : 5;
                if (code == 4) continue; // EINTR：尚未写入；短写由调用者按实际偏移继续。
                PyBaseException error = code == 32 ? PyBrokenPipeError.FromWrite()
                    : new PyOSError($"[Errno {code}] {Marshal.GetPInvokeErrorMessage(code)}");
                throw (PyBaseException)PyErrors.PrepareRaise(error);
            }
        }
    }
}
#endif
