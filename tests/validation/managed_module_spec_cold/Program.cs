using System.Reflection;
using System.Runtime.Loader;
var dll=Path.GetFullPath(args[0]);
var asm=AssemblyLoadContext.Default.LoadFromAssemblyPath(dll);
AssemblyLoadContext.Default.Resolving += (ctx, name) => {var p=Path.Combine(Path.GetDirectoryName(dll)!,name.Name+".dll");return File.Exists(p)?ctx.LoadFromAssemblyPath(p):null;};
var t=asm.GetType("RyuPy.Runtime.PyModuleSpec",true)!;
var f=BindingFlags.Static|BindingFlags.NonPublic;
var make=t.GetMethod("New",f)!;
var get=t.GetMethod("Get",f)!;
if(args.Length>3){_=t.GetProperty("Type",f)!.GetValue(null);if(args[3]=="warm"){_=make.Invoke(null,new object[]{"pre",new object(),"pre.py",false});}}
int saw=0;
int workers=int.Parse(args[1]), count=int.Parse(args[2]);
var errs=new System.Collections.Concurrent.ConcurrentDictionary<string,int>();
using var barrier=new Barrier(workers);
var ths=Enumerable.Range(0,workers).Select(i=>new Thread(()=>{
barrier.SignalAndWait();
for(int j=0;j<count;j++){try{
var key=$"m_{i}_{j}"; var spec=make.Invoke(null,new object[]{key,new object(),key+".py",false})!;
var n=get.Invoke(null,new[]{spec,(object)"name"}); if(!key.Equals(n))throw new Exception("lost name");
get.Invoke(null,new[]{spec,(object)"cached"});
}catch(Exception ex){var e=ex.GetBaseException();if(Interlocked.Exchange(ref saw,1)==0)Console.WriteLine(e.StackTrace);errs.AddOrUpdate(e.GetType().Name+": "+e.Message,1,(_,v)=>v+1);}}
})).ToArray(); foreach(var th in ths)th.Start();foreach(var th in ths)th.Join();
Console.WriteLine($"{workers}x{count} errors={errs.Values.Sum()}");foreach(var e in errs.Take(8))Console.WriteLine($"{e.Value} {e.Key}");return errs.IsEmpty?0:1;
