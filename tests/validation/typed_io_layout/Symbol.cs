using System;
using RyuPy.Runtime;
// 只读取引导阶段的内部 ABI。RawControl 为冷加载负对照，禁止作为产品接口。
using System.Runtime.InteropServices;
namespace RyuPy.CPython.Tests;
internal static class Symbol
{
    private static T UnderLease<T>(Func<T> body)
    {
#if CARRIER_CONTROL
        return CPythonHost.Instance!.PythonCall(body);
#else
        // 仅适用于此处持 GIL 的冻结、取新引用、释放。普通用户回调继续使用原有调用合同。
        using var held = CPythonHost.Instance!.Enter();
        return body();
#endif
    }

    private const string Lib = "layout.so";
    [DllImport(Lib)] private static extern int lock_lookup();
    [DllImport(Lib)] private static extern nint acquire_lookup();
    [DllImport(Lib)] private static extern void stop_lookup();
    [DllImport(Lib)] private static extern int lock_boot_utf8();
    [DllImport(Lib)] private static extern nint acquire_boot_utf8();
    [DllImport(Lib)] private static extern void stop_boot_utf8();
    internal static object RawControl() => UnderLease(() =>
    {
        if (lock_lookup()!=1) throw new Exception("cannot freeze _codecs.lookup");
        nint owned = acquire_lookup();
        if (owned == 0) throw new Exception("stale lookup");
        return CPythonHost.Instance!.FromOwned(owned)!;
    });
    internal static object Lookup()
    {
        if (!UnderLease(() => lock_lookup()==1 && lock_boot_utf8()==1))
            throw new Exception("cannot freeze verified bootstrap _codecs.lookup");
        return PyNativeFunctions.Create("lookup", ["encoding"], [null], 1, args =>
        {
            if (args[0] is not string encoding || encoding != "utf-8")
                throw new PyNotImplementedError("codec outside frozen utf-8 interface");
            return UnderLease(() =>
            {
                nint ptr = acquire_boot_utf8();
                if (ptr == 0) throw new Exception("altered bootstrap codec");
                return CPythonHost.Instance!.FromOwned(ptr);
            });
        }, ["posonly"]);
    }
    [DllImport(Lib)] private static extern int rp_cil_lock_text_layout();
    [DllImport(Lib)] private static extern nint rp_cil_text_layout();
    [DllImport(Lib)] private static extern void rp_cil_release_text_layout();
    internal static void Start()
    {
        if (UnderLease(() => rp_cil_lock_text_layout()) != 1)
            throw new Exception("没有可信的 _io.TextIOWrapper");
    }
    internal static object Root() => UnderLease(() =>
    {
        nint owned = rp_cil_text_layout();
        if (owned == 0) throw new Exception("已冻结的 _io.TextIOWrapper 被修改");
        return CPythonHost.Instance!.FromOwned(owned)!;
    });
    internal static void Stop() => UnderLease(() => { stop_boot_utf8(); stop_lookup(); rp_cil_release_text_layout();return 0; });
}
