using Microsoft.Diagnostics.Tracing;
using Microsoft.Diagnostics.Tracing.Parsers;
using System.Globalization;
using System.Text.Json;
// Only exact own default NativeAOT trace: no stack reconstruction or sampled allocation inference.
var pids=new HashSet<int>();
var start=new List<object>();var stop=new List<object>();var heap=new List<object>();
static object Entry(TraceEvent e)
{
    var payload=new Dictionary<string,string>();
    for(int i=0;i<e.PayloadNames.Length;i++)
        payload.Add(e.PayloadNames[i],Convert.ToString(e.PayloadValue(i),CultureInfo.InvariantCulture)??"");
    return new {pid=e.ProcessID,payload};
}
int rawLost;
using(var raw=new EventPipeEventSource(args[0]))
{
    raw.Clr.GCStart+=e=>{pids.Add(e.ProcessID);start.Add(Entry(e));};
    raw.Clr.GCStop+=e=>{pids.Add(e.ProcessID);stop.Add(Entry(e));};
    raw.Clr.GCHeapStats+=e=>{pids.Add(e.ProcessID);heap.Add(Entry(e));};
    raw.Process();rawLost=raw.EventsLost;
}
Console.WriteLine(JsonSerializer.Serialize(new{rawLost,pids=pids.ToArray(),start,stop,heap}));
