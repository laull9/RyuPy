using System.Runtime.CompilerServices;
for(int i=0;i<16000;i++)
    if(args[0]=="int") IntAllocSite(i); else ShortAllocSite(i);
Console.WriteLine("ok");
[MethodImpl(MethodImplOptions.NoInlining)]
static void IntAllocSite(int i){ var a=new int[1000]; a[0]=i; GC.KeepAlive(a); }
[MethodImpl(MethodImplOptions.NoInlining)]
static void ShortAllocSite(int i){ var a=new short[2000]; a[0]=(short)i; GC.KeepAlive(a); }
