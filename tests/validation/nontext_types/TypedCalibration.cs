// 两个校准进程各只产生一种主导样本类型；保持分配可观察，不强制 GC。
for (int i=0;i<16000;i++)
    if (args[0]=="int") { var a = new int[1000]; a[0]=i; GC.KeepAlive(a); }
    else { var a = new short[2000]; a[0]=(short)i; GC.KeepAlive(a); }
Console.WriteLine("ok");
