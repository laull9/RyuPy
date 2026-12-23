// 只读退出收据：不改变调用循环，也不在进程退出时请求 GC。调用者另计观察可能触发的初始化。
using System;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;
public static partial class PyPic
{
    internal static (int Super, int Args, int Prepared, int Getter, int Pages, int Width, int Gen, int Capacity) InspectExistingStorage()
    {
        int super = 0;
        foreach (ref readonly var entry in SuperEntries.AsSpan()) if (entry.Valid != 0) super++;
        static int Used(object?[][] rows)
        {
            int n = 0;
            foreach (var row in rows) if (row is not null) n++;
            return n;
        }
        return (super, Used(ArgScratch), Used(PreparedScratch), Used(GetterScratch),
            CallEntries.AllocatedPageCount + MethodEntries.AllocatedPageCount + GetAttrEntries.AllocatedPageCount + SetAttrEntries.AllocatedPageCount,
            Unsafe.SizeOf<SuperEntry>(), GC.GetGeneration(SuperEntries), SuperEntries.Length);
    }
}
