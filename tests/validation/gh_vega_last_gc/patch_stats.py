"""Temporary evidence-only instrumentation of the own CI checkout; never a product commit."""
import hashlib,pathlib,subprocess as sp
p=pathlib.Path('runtime/RyuPy.Runtime/PyStats.cs');s=p.read_bytes()
assert sp.check_output(['git','hash-object',str(p)]).strip()==b'9d37bd001782e501ca14cf788c68eb7f5ad7f0a5'
assert not sp.check_output(['git','status','--porcelain','--untracked-files=no'])
old=b'        var json = new StringBuilder();'
new=b'        GCMemoryInfo lastGc = GC.GetGCMemoryInfo(GCKind.Any);\n        var json = new StringBuilder();'
assert s.count(old)==1;s=s.replace(old,new)
old=b'        Field(json, "heap_bytes", GC.GetTotalMemory(forceFullCollection: false), last: true);'
new=b'''        Field(json, "heap_bytes", GC.GetTotalMemory(forceFullCollection: false));
        Field(json, "last_gc_index", lastGc.Index);
        Field(json, "last_gc_generation", lastGc.Generation);
        Field(json, "last_gc_heap_bytes", lastGc.HeapSizeBytes);
        Field(json, "last_gc_fragmented_bytes", lastGc.FragmentedBytes);
        Field(json, "last_gc_committed_bytes", lastGc.TotalCommittedBytes);
        Field(json, "last_gc_promoted_bytes", lastGc.PromotedBytes);
        Field(json, "last_gc_pinned_objects", lastGc.PinnedObjectsCount);
        Field(json, "last_gc_compacted", lastGc.Compacted ? 1 : 0);
        Field(json, "last_gc_concurrent", lastGc.Concurrent ? 1 : 0);
        ReadOnlySpan<GCGenerationInfo> generations = lastGc.GenerationInfo;
        for (int i = 0; i < generations.Length; i++)
        {
            Field(json, $"last_gc_gen{i}_size_before", generations[i].SizeBeforeBytes);
            Field(json, $"last_gc_gen{i}_fragmented_before", generations[i].FragmentationBeforeBytes);
            Field(json, $"last_gc_gen{i}_size_after", generations[i].SizeAfterBytes);
            Field(json, $"last_gc_gen{i}_fragmented_after", generations[i].FragmentationAfterBytes);
        }
        Field(json, "last_gc_generation_count", generations.Length, last: true);'''
assert s.count(old)==1;s=s.replace(old,new)
p.write_bytes(s)
assert sp.check_output(['git','status','--porcelain','--untracked-files=no']).decode().splitlines()==[' M runtime/RyuPy.Runtime/PyStats.cs']
print('DIAGNOSTIC_ONLY_STATS_SOURCE_SHA256',hashlib.sha256(s).hexdigest())
