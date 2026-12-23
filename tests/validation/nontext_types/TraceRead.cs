using Microsoft.Diagnostics.Tracing;
using System.Text.Json;
// 只读取 CLR 的 GC 分配 tick，不收集 CPU、IP 栈、系统级事件。
using var src = new EventPipeEventSource(args[0]);
var bins = new Dictionary<string,int>(); var pids = new HashSet<int>(); long span = 0, sampledSizes = 0; int records=0, empty=0;
src.Clr.GCAllocationTick += e => {
    records++; pids.Add(e.ProcessID);
    if (string.IsNullOrWhiteSpace(e.TypeName)) { empty++; return; }
    bins.TryGetValue(e.TypeName, out var n); bins[e.TypeName] = n+1;
    span += e.AllocationAmount64; sampledSizes += e.ObjectSize;
};
src.Process();
Console.WriteLine(JsonSerializer.Serialize(new { records,empty,lost=src.EventsLost,span,sampledSizes,pids=pids.Count,bins }));
