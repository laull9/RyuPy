// 独立分配观察：调用真实生成PE的普通动态方法与实际公开owner，不运行模拟函数。
// 不强制GC、不使用Profiler、不记录计时。每臂全新CLR进程先预热，后只读本线程分配计数。
using System.Reflection;
using System.Runtime.Loader;
static class Program
{
    const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
    static void Require(bool value, string label)
    {
        if (!value) throw new InvalidOperationException(label);
    }
    static int Main(string[] args)
    {
        Require(args.Length == 2, "真实runtime + PE");
        string runtime = Path.GetFullPath(args[0]);
        var assembly = AssemblyLoadContext.Default.LoadFromAssemblyPath(runtime);
        Require(Path.GetFullPath(assembly.Location) == runtime, "runtime来源");
        string product = Path.GetFullPath(args[1]);
        var generated = AssemblyLoadContext.Default.LoadFromAssemblyPath(product);
        Require(Path.GetFullPath(generated.Location) == product, "生成PE来源");
        var entry = generated.EntryPoint!;
        Require((int)entry.Invoke(null, [Array.Empty<string>()])! == 0, "真实入口");
        var module = generated.GetType("RyuPy.Generated.Module", throwOnError: true)!;
        var getter = module.GetMethod("__mod_get_0", Any)!;
        var owner = getter.Invoke(null, ["hot_identity"]);
        var leaf = getter.Invoke(null, ["leaf_identity"]);
        Require(owner?.GetType().FullName == "RyuPy.Runtime.PyFunction"
            && leaf?.GetType().FullName == "RyuPy.Runtime.PyFunction"
            && !ReferenceEquals(owner, leaf), "真正发布函数对象");
        var method = module.GetMethods(Any).Single(x => x.Name.EndsWith("_hot_identity", StringComparison.Ordinal));
        var invoke = method.CreateDelegate<Func<object, object, object>>();
        var sentinel = new object();
        for (int i = 0; i < 100000; i++)
            Require(ReferenceEquals(invoke(sentinel, owner!), sentinel), "warm真实返回身份");
        const int count = 300000;
        for (int block = 0; block < 3; block++)
        {
            long before = GC.GetAllocatedBytesForCurrentThread();
            bool same = true;
            for (int i = 0; i < count; i++)
                same &= ReferenceEquals(invoke(sentinel, owner!), sentinel);
            long delta = GC.GetAllocatedBytesForCurrentThread() - before;
            Require(same && delta >= 0, "真实调用返回身份/分配计数");
            Console.WriteLine($"ALLOC {block} {count} {delta}");
        }
        GC.KeepAlive(owner);
        GC.KeepAlive(sentinel);
        return 0;
    }
}
