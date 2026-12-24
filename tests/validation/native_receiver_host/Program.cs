// Actual default-runtime ordinary class identity and capture effect evidence only;
// not source graph admission and not a complex app result.
using System;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using RyuPy.Runtime;
static class Program {
    static void Need(bool ok,string label){if(!ok)throw new Exception(label);}
    static PyFunction Fn(string qual,string[] names,Func<object?[],object?> body){
        var name=qual.Split('.')[^1];
        var sig=PySignature.Create(name,names,names.Select(_=>"pos").ToArray(),names.Select(_=>"0").ToArray());
        var f=new PyFunction(name,sig,(self,args,keys,values)=>body(PyBinder.Bind(sig,args,keys,values,self.Defaults)),new object?[names.Length],false);
        PyOps.FunctionModule(f,"receiver_effect_witness");
        PyOps.FunctionMetadata(f,PyNone.Instance,[],[]);
        PyObject.SetAttr(f,"__qualname__",qual);
        return f;
    }
    static void Main(string[] args){
        var runtime=typeof(PyClass).Assembly.Location;
        var hash=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(runtime))).ToLowerInvariant();
        Need(hash==Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(args[0]))).ToLowerInvariant(),"actual loaded assembly identity");
        PySystem.InitializeCompiledBase("receiver_effect_witness.py",[]);
        var cls=(PyClass)PyOps.MakeClass("Ordinary",[],null);
        int initCalls=0, methodCalls=0;
        var d=new PyDict();d.Set("n",7L);
        var init=Fn("Ordinary.__init__",["self"],a=>{initCalls++;Need(a[0] is PyInstance x&&ReferenceEquals(x.Class,cls),"actual constructor receiver");PyObject.SetAttr(a[0],"data",d);return PyNone.Instance;});
        var get=Fn("Ordinary.get",["self"],a=>{methodCalls++;Need(a[0] is PyInstance x&&ReferenceEquals(x.Class,cls),"actual method receiver");return PyObject.GetAttr(a[0],"data");});
        PyObject.SetAttr(cls,"__init__",init);PyObject.SetAttr(cls,"get",get);PyOps.FinalizeOrdinaryClass(cls);
        var obj=cls.Invoke([],[],[]) as PyInstance??throw new Exception("ordinary actual instance");
        Need(obj.GetType()==typeof(PyInstance)&&ReferenceEquals(obj.Class,cls)&&initCalls==1,"actual ordinary layout");
        Need(ReferenceEquals(PyObject.GetAttr(obj,"data"),d),"actual field data identity");
        var bound=PyObject.GetAttr(obj,"get") as PyBoundMethod??throw new Exception("actual bound method");
        Need(ReferenceEquals(bound.Owner,cls)&&ReferenceEquals(bound.Self,obj)&&ReferenceEquals(bound.Target,get),"actual owner/self/source method identity");
        var flag=PyOps.IsModule(obj);var target=PyOps.CaptureModuleTarget(obj,"get");
        Need(!flag&&ReferenceEquals(target,obj),"ordinary receiver flag false and target original identity");
        Need(ReferenceEquals(PyOps.CallCapturedMethod(flag,target,"get",[],[],[]),d)&&methodCalls==1,"actual paired source call returns data");
        var replacement=Fn("Ordinary.get",["self"],a=>123L);
        PyObject.SetAttr(cls,"get",replacement);
        Need(Equals(PyOps.CallCapturedMethod(flag,target,"get",[],[],[]),123L),"ordinary no early-bind: class mutation changes later lookup");
        Need(ReferenceEquals(bound.Invoke([],[],[]),d)&&methodCalls==2,"previous actual bound object preserves old source function");
        PyObject.SetAttr(cls,"get",get);
        var module=PyModules.Import("sys");
        PyObject.SetAttr(obj,"data",module);
        Need(ReferenceEquals(PyOps.CallCapturedMethod(flag,target,"get",[],[],[]),module),"ordinary instance does not inherently remove module authority");
        PyObject.SetAttr(obj,"data",d);
        var c2=(PyClass)PyOps.MakeClass("DescriptorControl",[],null);
        int getterCalls=0;
        var getter=Fn("DescriptorControl.value",["self"],a=>{getterCalls++;return module;});
        PyObject.SetAttr(c2,"value",PyOps.Decorate(1,getter));PyOps.FinalizeOrdinaryClass(c2);
        var i2=c2.Invoke([],[],[]);
        Need(ReferenceEquals(PyObject.GetAttr(i2,"value"),module)&&getterCalls==1,"descriptor getter arbitrary source effect");
        var c3=(PyClass)PyOps.MakeClass("ClassMethodControl",[],null);
        var cm=Fn("ClassMethodControl.owner",["cls"],a=>a[0]);
        var wrapper=PyOps.Decorate(3,cm) as PyClassMethod??throw new Exception("actual fixed classmethod factory");
        Need(ReferenceEquals(wrapper.Value,cm),"actual fixed wrapper source target");
        PyObject.SetAttr(c3,"owner",wrapper);PyOps.FinalizeOrdinaryClass(c3);
        var i3=c3.Invoke([],[],[]);
        var cb=PyObject.GetAttr(c3,"owner") as PyBoundMethod??throw new Exception("class bound");
        var ib=PyObject.GetAttr(i3,"owner") as PyBoundMethod??throw new Exception("instance bound classmethod");
        Need(ReferenceEquals(cb.Owner,c3)&&ReferenceEquals(cb.Self,c3)&&ReferenceEquals(cb.Target,cm)&&ReferenceEquals(ib.Owner,c3)&&ReferenceEquals(ib.Self,c3)&&ReferenceEquals(ib.Target,cm),"actual classmethod class/instance source receiver identity");
        Need(ReferenceEquals(cb.Invoke([],[],[]),c3)&&ReferenceEquals(ib.Invoke([],[],[]),c3),"actual classmethod return");
        Console.WriteLine($"ACTUAL_ORDINARY_EFFECT_HOST runtime_sha={hash} ordinary_instance=true actual_source_method=true flag_false_original_target=true late_rebind_control=true module_field_control=true property_effect_control=true fixed_classmethod_identity=true source_authority_admission=false");
    }
}
