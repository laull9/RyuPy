// 实际生成PE和实际同ILC Runtime：旧宿主overlay反例现在只能经同一冻结字段setter。
using System.Reflection;
using System.Security.Cryptography;
using RyuPy.Runtime;

static class Program
{
    const BindingFlags PrivateInstance = BindingFlags.Instance | BindingFlags.NonPublic;
    static void Require(bool condition, string text)
    {
        if (!condition) throw new InvalidOperationException(text);
    }
    static object? Call(object? function, long arg=5) => PyOps.CallValue(function, [arg], [], []);
    static string Repr(object? value) => (string)PyOps.CallBuiltin("repr", [value], [], [])!;
    static string Sha(string path) => Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(path))).ToLowerInvariant();
    static T Owner<T>(PyModule module, string field) where T:Delegate
        => (T)typeof(PyModule).GetField(field, PrivateInstance)!.GetValue(module)!;
    static void Denied(Action action, string label)
    {
        try { action(); throw new InvalidOperationException("unexpected write: "+label); }
        catch (PyNotImplementedError) { Console.WriteLine("ACTUAL_HOST_FROZEN_REFUSED "+label); }
    }

    static int Main(string[] args)
    {
        Require(args.Length==2 && Sha(typeof(PyModules).Assembly.Location)==args[1],"actual ILC Runtime");
        var assembly=Assembly.LoadFrom(Path.GetFullPath(args[0]));
        Require((int)assembly.EntryPoint!.Invoke(null,[Array.Empty<string>()])! == 0,"actual entry");
        var subject=PyModules.Import("subject");var main=PyModules.Import("__main__");
        var getter=Owner<PyModuleGet>(subject,"get");var setter=Owner<PyModuleSet>(subject,"set");var init=Owner<PyModuleInit>(subject,"init");
        var type=assembly.GetType("RyuPy.Generated.Module",throwOnError:true);
        Require(getter.Method.DeclaringType==type && setter.Method.DeclaringType==type && init.Method.DeclaringType==type,"actual generated accessors");
        Require((bool)typeof(PyModule).GetMethod("MatchesLegacyRegistration",PrivateInstance)!.Invoke(subject,[init,getter,setter])!,"actual registration");
        Console.WriteLine($"ACTUAL_HOST_FROZEN_OWNER {getter.Method.Name} {setter.Method.Name} {init.Method.Name} {Sha(assembly.Location)}");
        var stable=getter("stable");var same=getter("same_target");var dynamic=getter("dynamic");var solo=getter("solo");
        var replacement=subject.GetAttr("replacement");var inside=subject.GetAttr("inside");var insideSame=subject.GetAttr("inside_same");var insideDynamic=subject.GetAttr("inside_dynamic");
        Require(ReferenceEquals(stable,main.GetAttr("frozen")),"actual from import");
        var modules=PyModules.Import("sys").GetAttr("modules");
        PyOps.SetItem(modules,"real_host_alias_for_frozen_subject",subject);
        var alias=PyModules.Import("real_host_alias_for_frozen_subject");
        Require(ReferenceEquals(alias,subject)&&ReferenceEquals(getter,Owner<PyModuleGet>(alias,"get")),"actual cache alias");

        PyObject.SetAttr(subject,"stable",stable);PyModules.SetDynamic(alias,"stable",stable);
        setter(subject,"same_target",same);PyModules.SetDynamic(alias,"same_target",same);
        PyModules.SetDynamic(alias,"dynamic",dynamic);
        Denied(()=>PyObject.SetAttr(subject,"stable",replacement),"normal");
        Denied(()=>PyModules.SetDynamic(alias,"stable",replacement),"host alias");
        Denied(()=>setter(subject,"stable",replacement),"actual setter delegate");
        Denied(()=>subject.SetAttr("same_target",replacement),"same-ref host write cannot overlay");
        Denied(()=>PyModules.SetDynamic(alias,"dynamic",replacement),"dynamic direct");
        Require(ReferenceEquals(subject.GetAttr("stable"),stable)&&ReferenceEquals(getter("stable"),stable),"actual stable field");
        Require(ReferenceEquals(subject.GetAttr("same_target"),same)&&ReferenceEquals(getter("same_target"),same),"actual same field");
        Require(ReferenceEquals(subject.GetAttr("dynamic"),dynamic)&&ReferenceEquals(getter("dynamic"),dynamic),"actual dynamic field");
        Require(Equals(Call(inside),6L)&&Equals(Call(insideSame),7L)&&Repr(Call(insideDynamic))=="('old', 5)"&&Equals(Call(main.GetAttr("frozen")),6L),"actual old body/alias");
        PyModules.SetDynamic(alias,"solo",replacement);
        Require(ReferenceEquals(subject.GetAttr("solo"),replacement)&&ReferenceEquals(getter("solo"),solo),"unrelated host overlay");
        var marker=new object();PyModules.SetDynamic(subject,"a_new_unlisted_field",marker);Require(ReferenceEquals(subject.GetAttr("a_new_unlisted_field"),marker),"undeclared");
        Denied(()=>PyObject.DelAttr(subject,"stable"),"unchanged Legacy delete");
        Require(ReferenceEquals(subject.GetAttr("stable"),stable),"failed delete no overlay");
        string ordinary="old_frozen_host_control_"+Guid.NewGuid().ToString("N");
        PyModules.Register(ordinary,"","old.py",()=>{},_=>throw new PyAttributeError("missing"),PyModules.SetDynamic);
        var prior=PyModules.Import(ordinary);prior.SetAttr("f",marker);PyModules.SetDynamic(prior,"g",marker);
        Require(ReferenceEquals(prior.GetAttr("f"),marker)&&ReferenceEquals(prior.GetAttr("g"),marker),"old host actual setter");
        Console.WriteLine("ACTUAL_HOST_FROZEN_COMPLETE");
        return 0;
    }
}
