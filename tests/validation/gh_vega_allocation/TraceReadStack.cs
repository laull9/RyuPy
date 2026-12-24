using Microsoft.Diagnostics.Tracing;
using Microsoft.Diagnostics.Tracing.Etlx;
using Microsoft.Diagnostics.Tracing.Parsers;
using System.Text.Json;
// 只读取自身托管进程分配采样/管理栈；非CPU堆栈、非全量对象字节。
var rawPids = new HashSet<int>(); int rawCount=0, rawLost;
using (var raw = new EventPipeEventSource(args[0]))
{
    raw.Clr.GCAllocationTick += e => { rawCount++; rawPids.Add(e.ProcessID); };
    raw.Process(); rawLost=raw.EventsLost;
}
using var log = new TraceLog(TraceLog.CreateFromEventPipeDataFile(args[0]));
using var src = log.Events.GetSource();
var pids = new HashSet<int>();
var types = new Dictionary<string,int>();
var runtimeFrames = new Dictionary<string,int>();
var stackTypes = new Dictionary<string,int>();
var calibration = new Dictionary<string,int>();
int records=0, withStack=0, resolved=0, runtimeResolved=0, unnamed=0;
static void Increment(Dictionary<string,int> counts,string key) => counts[key]=counts.GetValueOrDefault(key)+1;
src.Clr.GCAllocationTick += e => {
    records++; pids.Add(e.ProcessID);
    string type=string.IsNullOrWhiteSpace(e.TypeName)?"<unnamed>":e.TypeName;
    if(type=="<unnamed>")unnamed++;
    Increment(types,type);
    var index=e.CallStackIndex();
    if(index==CallStackIndex.Invalid) return;
    withStack++;
    var names=new List<string>();
    for(var f=index;f!=CallStackIndex.Invalid;f=log.CallStacks.Caller(f))
    {
        if(names.Count>=256)break;
        var addr=log.CallStacks.CodeAddressIndex(f);
        if(addr==CodeAddressIndex.Invalid)continue;
        var method=log.CodeAddresses.MethodIndex(addr);
        if(method==MethodIndex.Invalid)continue;
        var name=log.CodeAddresses.Methods[method].FullMethodName;
        if(!string.IsNullOrWhiteSpace(name))names.Add(name);
    }
    if(names.Count==0)return;
    resolved++;
    Increment(stackTypes,type);
    foreach(string marker in new[]{"IntAllocSite","ShortAllocSite"})
        if(names.Any(n=>n.Contains(marker,StringComparison.Ordinal)))Increment(calibration,type+"|"+marker);
    var runtime=names.Where(n=>n.Contains("RyuPy.Runtime.",StringComparison.Ordinal)).Take(2).ToArray();
    if(runtime.Length!=0){runtimeResolved++;Increment(runtimeFrames,type+"|"+string.Join(" <- ",runtime));}
};
src.Process();
Console.WriteLine(JsonSerializer.Serialize(new { rawCount,rawLost,rawPids=rawPids.ToArray(),records,pids=pids.ToArray(),withStack,resolved,runtimeResolved,unnamed,types,stackTypes,calibration,runtimeFrames }));
