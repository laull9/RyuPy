// 冷登记的真实execute、初始化世代和活D，不用公开名称替代实际来源。
using System;
using System.Collections.Generic;
using System.Linq;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class ReceiverStarTests
{
    private sealed class Graph
    {
        internal readonly string Owner="rs_target_"+Guid.NewGuid().ToString("N");
        internal readonly string Source="rs_source_"+Guid.NewGuid().ToString("N");
        internal PyModuleExecute OwnerExecute=null!, SourceExecute=null!;
        internal void Register(Action<object> owner, Action<object> source)
        {
            OwnerExecute=c=>owner(c); SourceExecute=c=>source(c);
            PyModules.RegisterInstanceSourceLocated(Owner,"",Owner+".py",1,"/virtual/"+Owner+".py",false,OwnerExecute);
            PyModules.RegisterInstanceSourceLocated(Source,"",Source+".py",1,"/virtual/"+Source+".py",false,SourceExecute);
        }
        internal void Bind(long sequence=0,long start=10,long end=30)
            => PyModuleInstances.BindReceiverStarSite(Owner,OwnerExecute,sequence,start,end,Source,SourceExecute);
        internal void Star(object context,long sequence=0,long start=10,long end=30)
            => PyModuleInstances.ImportReceiverStar(context,Owner,sequence,start,end,Source);
        internal PyDict Current() => Assert.IsType<PyDict>(PyModules.Import(Owner).GetAttr("__dict__"));
    }

    [Fact]
    public void RealErrorPrefixAndCachedSourceRetryUseNewDictionary()
    {
        var graph=new Graph();
        var attempts=new List<PyDict>();
        var value=new PyList([1L]);
        int initialized=0;
        graph.Register(c=>{
            attempts.Add(graph.Current());
            PyModuleInstances.StoreName(c,"same",PyNone.Instance);
            graph.Star(c);
        },c=>{
            initialized++;
            PyModuleInstances.StoreName(c,"first",value);
            PyModuleInstances.StoreName(c,"same",3L);
            PyModuleInstances.StoreName(c,"last",true);
            PyModuleInstances.StoreName(c,"__all__",new PyList(["first","same",7L,"last"]));
        });
        graph.Bind();
        Assert.Throws<PyTypeError>(()=>PyModules.Import(graph.Owner));
        Assert.False(PyModules.TryCached(graph.Owner,out _));
        Assert.True(PyModules.TryCached(graph.Source,out var live));
        Assert.Same(value,attempts[0].Get("first"));
        Assert.Equal(3L,attempts[0].Get("same"));
        Assert.False(attempts[0].TryGet("last",out _));
        Assert.Equal(new[]{"same","first"},attempts[0].Keys.Cast<string>().Where(k=>!k.StartsWith('_')));
        live.SetAttr("__all__",new PyTuple(["first","same","missing","last"]));
        Assert.Throws<PyAttributeError>(()=>PyModules.Import(graph.Owner));
        Assert.False(PyModules.TryCached(graph.Owner,out _));
        Assert.NotSame(attempts[0],attempts[1]);
        live.SetAttr("__all__",new PyList(["first","same","last"]));
        var owner=PyModules.Import(graph.Owner);
        Assert.Equal(1,initialized);
        Assert.Same(attempts[2],owner.GetAttr("__dict__"));
        Assert.Same(live,PyModules.Import(graph.Source));
        Assert.Equal(true,owner.GetAttr("last"));
        Assert.False(attempts[0].TryGet("last",out _));
        Assert.False(attempts[1].TryGet("last",out _));
    }

    [Fact]
    public void RepeatedSiteAndColdCodeIdentityAreChecked()
    {
        var graph=new Graph();
        object? stale=null;
        int sourceStarts=0;
        graph.Register(c=>{
            if(stale is null){stale=c;throw new PyValueError("first generation");}
            Assert.Throws<PyNotImplementedError>(()=>graph.Star(stale));
            Assert.Throws<PyNotImplementedError>(()=>graph.Star(c,1,40,60));
            Assert.Throws<PyNotImplementedError>(()=>graph.Star(c,0,11,30));
            graph.Star(c);
            graph.Star(c,1,40,60);
            Assert.Throws<PyNotImplementedError>(()=>graph.Star(c,1,40,60));
        },c=>{
            sourceStarts++;
            PyModuleInstances.StoreName(c,"visible",new PyList([]));
            PyModuleInstances.StoreName(c,"_hidden",true);
        });
        Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindReceiverStarSite(
            graph.Owner,c=>{},0,10,30,graph.Source,graph.SourceExecute));
        graph.Bind();
        Assert.Throws<PyNotImplementedError>(()=>graph.Bind());
        graph.Bind(1,40,60);
        Assert.Throws<PyValueError>(()=>PyModules.Import(graph.Owner));
        var owner=PyModules.Import(graph.Owner);
        Assert.Same(owner.GetAttr("visible"),PyModules.Import(graph.Source).GetAttr("visible"));
        Assert.Throws<PyAttributeError>(()=>owner.GetAttr("_hidden"));
        Assert.Equal(1,sourceStarts);
    }

    [Fact]
    public void ReplacedRegisteredSourceCannotUseOldSite()
    {
        var graph=new Graph();
        int replacement=0;
        graph.Register(c=>graph.Star(c),c=>PyModuleInstances.StoreName(c,"x",1L));
        graph.Bind();
        PyModules.RegisterInstanceSourceLocated(graph.Source,"",graph.Source+".py",1,
            "/virtual/"+graph.Source+".py",false,c=>replacement++);
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(graph.Owner));
        Assert.Equal(0,replacement);
        Assert.False(PyModules.TryCached(graph.Owner,out _));
        Assert.False(PyModules.TryCached(graph.Source,out _));
    }

    [Fact]
    public void UnsafeOldValueDoesNotRollbackEarlierKeys()
    {
        var graph=new Graph();
        PyDict? prefix=null;
        var old=new PyList([]);
        graph.Register(c=>{
            prefix=graph.Current();
            PyModuleInstances.StoreName(c,"shared",old);
            graph.Star(c);
        },c=>{
            PyModuleInstances.StoreName(c,"first",2L);
            PyModuleInstances.StoreName(c,"shared",3L);
            PyModuleInstances.StoreName(c,"__all__",new PyList(["first","shared"]));
        });
        graph.Bind();
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(graph.Owner));
        Assert.NotNull(prefix);
        Assert.Equal(2L,prefix.Get("first"));
        Assert.Same(old,prefix.Get("shared"));
        Assert.False(PyModules.TryCached(graph.Owner,out _));
    }

    [Fact]
    public void ActiveSourceAndWarmMetadataCannotBecomeAuthority()
    {
        var active=new Graph();
        active.Register(c=>active.Star(c),c=>{
            PyModuleInstances.StoreName(c,"early",1L);
            PyModules.Import(active.Owner);
        });
        active.Bind();
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(active.Source));
        Assert.False(PyModules.TryCached(active.Owner,out _));
        Assert.False(PyModules.TryCached(active.Source,out _));
        var warm=new Graph();
        warm.Register(c=>warm.Star(c),c=>PyModuleInstances.StoreName(c,"early",1L));
        warm.Bind();
        var source=PyModules.Import(warm.Source);
        source.SetAttr("__loader__",PyNone.Instance);
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(warm.Owner));
        Assert.Same(source,PyModules.Import(warm.Source));
    }
}
