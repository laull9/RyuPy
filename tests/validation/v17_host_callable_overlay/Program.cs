// 真实生成PE与实际ILC同runtime的只读旧缺陷探针；不假装CPython存在这个CLR宿主API。
using System.Reflection;
using System.Security.Cryptography;
using RyuPy.Runtime;

static class Program
{
    const BindingFlags PrivateInstance = BindingFlags.Instance | BindingFlags.NonPublic;
    static void Require(bool value, string message)
    {
        if (!value) throw new InvalidOperationException(message);
    }
    static object? Call(object? function, long arg=5) => PyOps.CallValue(function, [arg], [], []);
    static string Repr(object? value) => (string)PyOps.CallBuiltin("repr", [value], [], [])!;
    static string Sha(string path) => Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(path))).ToLowerInvariant();
    static T Owner<T>(PyModule module, string field) where T:Delegate
        => (T)typeof(PyModule).GetField(field, PrivateInstance)!.GetValue(module)!;
    static void Print(string label, params object?[] values)
        => Console.WriteLine(label+" "+string.Join(" ", values.Select(Repr)));
    static int Main(string[] args)
    {
        Require(args.Length == 2 && Sha(typeof(PyModules).Assembly.Location)==args[1], "实际同ILC Runtime SHA");
        var assembly=Assembly.LoadFrom(Path.GetFullPath(args[0]));
        var entry=assembly.EntryPoint!;
        Require((int)entry.Invoke(null, [Array.Empty<string>()])! == 0, "真实编译入口执行");
        var subject=PyModules.Import("subject");
        var main=PyModules.Import("__main__");
        var getter=Owner<PyModuleGet>(subject, "get");
        var setter=Owner<PyModuleSet>(subject, "set");
        var init=Owner<PyModuleInit>(subject, "init");
        var generated=assembly.GetType("RyuPy.Generated.Module", throwOnError:true);
        Require(getter.Method.DeclaringType==generated && setter.Method.DeclaringType==generated
            && init.Method.DeclaringType==generated, "实际generated getter/setter/init owner");
        var matches=typeof(PyModule).GetMethod("MatchesLegacyRegistration", PrivateInstance)!;
        Require((bool)matches.Invoke(subject,[init,getter,setter])!, "实际immutable注册三delegate");
        Console.WriteLine($"ACTUAL_HOST_OWNER {getter.Method.Name} {setter.Method.Name} {init.Method.Name} {Sha(assembly.Location)}");
        var stable=getter("stable");var dynamic=getter("dynamic");var same=getter("same_target");var solo=getter("solo");
        var replacement=subject.GetAttr("replacement");
        var inside=subject.GetAttr("inside");var insideDynamic=subject.GetAttr("inside_dynamic");var insideSame=subject.GetAttr("inside_same");
        Require(ReferenceEquals(stable, subject.GetAttr("stable")) && ReferenceEquals(stable,main.GetAttr("frozen")), "真实公开/早先from import");
        Require(Equals(Call(inside),6L) && Equals(Call(insideSame),7L) && Equals(Call(solo),15L), "真实基线");

        // 普通实际setter写原field，不引入overlay；旧typed direct仍错误执行旧定义。
        PyObject.SetAttr(subject,"stable",replacement);
        Require(ReferenceEquals(getter("stable"),replacement) && ReferenceEquals(subject.GetAttr("stable"),replacement), "正常setter实际字段");
        Print("ACTUAL_NORMAL_SETTER",Call(subject.GetAttr("stable")),Call(inside),Call(main.GetAttr("frozen")));
        Require(Equals(Call(subject.GetAttr("stable")),"host replacement") && Equals(Call(inside),6L), "实际旧typed direct错误");
        subject.SetAttr("stable",stable);
        Require(ReferenceEquals(getter("stable"),stable) && ReferenceEquals(subject.GetAttr("stable"),stable), "正常恢复");

        // 真实sys.modules缓存别名，不按字符串重找注册权限。
        var modules=PyModules.Import("sys").GetAttr("modules");
        PyOps.SetItem(modules,"real_host_alias_for_subject",subject);
        var alias=PyModules.Import("real_host_alias_for_subject");
        Require(ReferenceEquals(alias,subject) && ReferenceEquals(getter,Owner<PyModuleGet>(alias,"get")), "真实alias同模块同delegate");
        PyModules.SetDynamic(alias,"stable",replacement);
        Require(ReferenceEquals(subject.GetAttr("stable"),replacement) && ReferenceEquals(getter("stable"),stable), "真实host overlay遮蔽实际字段");
        Print("ACTUAL_DIRECT_HOST_OVERLAY",Call(subject.GetAttr("stable")),Call(inside),Call(main.GetAttr("frozen")));
        Require(Equals(Call(inside),6L) && Equals(Call(subject.GetAttr("stable")),"host replacement"), "旧typed实际分离");
        setter(subject,"stable",stable);
        Require(ReferenceEquals(getter("stable"),stable) && ReferenceEquals(subject.GetAttr("stable"),replacement), "真实setter delegate不能撤overlay");
        subject.SetAttr("stable",stable);
        Require(ReferenceEquals(getter("stable"),stable) && ReferenceEquals(subject.GetAttr("stable"),replacement), "正常set不能撤overlay");
        Print("ACTUAL_RESTORE_FIELD_NOT_OVERLAY",Call(getter("stable")),Call(subject.GetAttr("stable")),Call(inside));

        PyModules.SetDynamic(subject,"same_target",same);
        subject.SetAttr("same_target",replacement);
        Require(ReferenceEquals(getter("same_target"),replacement) && ReferenceEquals(subject.GetAttr("same_target"),same), "同引用host写也建立overlay");
        Print("ACTUAL_SAME_REFERENCE_OVERLAY",Call(getter("same_target")),Call(subject.GetAttr("same_target")),Call(insideSame));

        PyModules.SetDynamic(subject,"dynamic",replacement);
        Require(ReferenceEquals(getter("dynamic"),dynamic) && ReferenceEquals(subject.GetAttr("dynamic"),replacement), "Dynamic真实字段与overlay分离");
        Print("ACTUAL_DYNAMIC_DIRECT_OVERLAY",Call(subject.GetAttr("dynamic")),Call(insideDynamic));
        Require(Repr(Call(insideDynamic))=="('old', 5)", "旧Dynamic direct仍执行私有来源");

        PyModules.SetDynamic(subject,"solo",replacement);
        Require(ReferenceEquals(getter("solo"),solo) && ReferenceEquals(subject.GetAttr("solo"),replacement), "没有内部direct依赖的合法host overlay");
        Print("ACTUAL_NO_DIRECT_OVERLAY",Call(subject.GetAttr("solo")),Call(getter("solo")));
        var marker=new object();
        PyModules.SetDynamic(subject,"a_new_unlisted_field",marker);
        Require(ReferenceEquals(subject.GetAttr("a_new_unlisted_field"),marker), "未声明普通动态字段");
        try { _=getter("a_new_unlisted_field");throw new InvalidOperationException("伪造静态export"); }
        catch(PyAttributeError) { Console.WriteLine("ACTUAL_UNKNOWN_FIELD_DYNAMIC_ONLY"); }
        try { PyObject.DelAttr(subject,"stable");throw new InvalidOperationException("旧Legacy删除冒充支持"); }
        catch(PyNotImplementedError) {
            Require(ReferenceEquals(subject.GetAttr("stable"),replacement) && ReferenceEquals(getter("stable"),stable), "失败删除不改绑定");
            Console.WriteLine("ACTUAL_LEGACY_DELETE_REFUSED");
        }

        // 旧宿主实际注册 setter==SetDynamic 本身，活动态属性合法，无 receipt 无新递归。
        PyModules.Register("old_host_overlay_ordinary","", "", ()=>{}, _=>throw new PyAttributeError("missing"),PyModules.SetDynamic);
        var old=PyModules.Import("old_host_overlay_ordinary");
        Require(Owner<PyModuleSet>(old,"set")== (PyModuleSet)PyModules.SetDynamic, "旧真实host setter");
        old.SetAttr("field",marker);
        Require(ReferenceEquals(old.GetAttr("field"),marker), "旧宿主普通动态setter");
        PyModules.SetDynamic(old,"other",marker);
        Require(ReferenceEquals(old.GetAttr("other"),marker), "旧宿主直接API");
        Console.WriteLine("ACTUAL_OLD_HOST_SETDYNAMIC_CONTROL");
        Console.WriteLine("COMPLETE_ACTUAL_V17_HOST_OVERLAY_DIAGNOSIS");
        return 0;
    }
}
