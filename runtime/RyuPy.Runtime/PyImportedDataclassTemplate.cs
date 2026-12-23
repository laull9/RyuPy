// 只认正在执行的真实接收模块和已完成的来源模块；同名对象、失败重试和后置重绑不授予模板能力。
using System;
namespace RyuPy.Runtime;

internal sealed partial class PyDataclassTemplate
{
    private PyModules.TemplateExecution? _issuedModule;
    private object? _issuedHook, _issuedNew;
    private LinkedTemplate? _linked;

    private sealed record LinkedTemplate(ModuleExecutionSource Receiver, PyModules.TemplateExecution Target, PyDataclassTemplate Issuer)
    {
        internal void CheckParent(PyClass parent)
        {
            var source = Issuer.Owner;
            if (PyModules.TemplateModule(source, 2) is not { } live || live != Issuer._issuedModule
                || Target != PyModules.TemplateModule(Receiver, 0)
                || !parent.Attributes.TryGetValue("__init_subclass__", out var hook) || !ReferenceEquals(Issuer._issuedHook, hook)
                || !parent.Attributes.TryGetValue("__new__", out var alloc) || !ReferenceEquals(Issuer._issuedNew, alloc)
                || live.Module.DynamicAttributes.ContainsKey(Issuer.Root)
                || !ReferenceEquals(source.Source!.LegacyGetter!(Issuer.Root), parent))
                throw Unsupported("stale imported template");
        }
    }

    internal static PyClass PrepareImported(string name, object?[] bases, string key)
    {
        string[] parts = key.Split('#');
        if (parts.Length != 3 || parts[0] == parts[1]
            || PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource receiver
            || receiver.Source?.InitialName != parts[0] || PyModules.TemplateModule(receiver, 1) is not { } module
            || bases is not [PyClass { Template: { } issuer } parent]
            || issuer.Owner.Source?.InitialName != parts[1] || issuer.Root != parts[2])
            throw Unsupported("imported base provenance");
        var proof = new LinkedTemplate(receiver, module, issuer);
        proof.CheckParent(parent);
        issuer.RequireRoot(parent);
        var child = (PyClass)PyOps.MakeClass(name, bases, null);
        child.Template = new PyDataclassTemplate(issuer.Owner, issuer.Root) { _linked = proof };
        return child;
    }
}

public static partial class PyModules
{
    internal readonly record struct TemplateExecution(PyModule Module, object Registration);

    // 接收方也可能在初始化完成后才第一次实例化子类；始终复核此前捕获的模块对象、注册getter。
    internal static TemplateExecution? TemplateModule(ModuleExecutionSource owner, int state)
    {
        if (PyProvider.Current is not null || owner.Source is not { IsInstance: false } unit
            || owner.Module is not string name || name != unit.InitialName || !Cache.TryGetValue(name, out var module)
            || module.Name != name || module.ForeignObject is not null || module.IsNativeRegistration
            || !(state == 0 ? module.State is 1 or 2 : module.State == state)
            || !Registry.TryGetValue(name, out var registration) || registration.InstanceCode is not null
            || registration.NativeRegistration || registration.Get != unit.LegacyGetter) return null;
        return new TemplateExecution(module, registration);
    }
}
