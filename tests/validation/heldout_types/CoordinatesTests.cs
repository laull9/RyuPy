using System;
using System.Collections.Generic;
namespace RyuPy.Runtime.Tests;
// 对两臂使用同一独立索引预言。此处验证 .NET 载体，不冒领相邻 Python 孤立代理的身份语义。
public sealed class AttributionRegexCoordinatesTests
{
    [Fact]
    public void RealCodeUnitsAndInvalidExtremeCoordinates()
    {
        var texts = new List<string> { "", "\0", "cat", "猫汉\0e\u0301", "\ud800A", "A\udfff", "\ud83d\ude02Z", "\ud800\udfff\ud800", new string('猫', 65537)+"\0" };
        var random = new Random(1729); char[] alphabet = ['A','猫','\0','\u0301','\ud800','\udfff','\ud802','\udc00'];
        for (int i=0;i<128;i++) { var chars=new char[random.Next(0,100)]; for(int j=0;j<chars.Length;j++) chars[j]=alphabet[random.Next(alphabet.Length)];texts.Add(new string(chars)); }
        foreach (string t in texts)
        {
            var boundaries = new List<int>{0}; var m = new PyRegexText(t);
            for (int i=0;i<t.Length;) { int w=char.IsSurrogatePair(t,i)?2:1; i+=w; boundaries.Add(i); }
            Assert.Same(t,m.Source); Assert.Same(t,m.Text); Assert.Equal(boundaries.Count-1,m.Length);
            for(int p=0;p<boundaries.Count;p++)
            {
                Assert.Equal(boundaries[p],m.Offsets[p]); Assert.Equal(p,m.Point(boundaries[p]));
                if(p>0 && boundaries[p]-boundaries[p-1]==2) Assert.Throws<PyRuntimeError>(()=>m.Point(boundaries[p]-1));
            }
            foreach(int p in new[]{-1,int.MinValue,boundaries.Count,int.MaxValue}) Assert.Throws<IndexOutOfRangeException>(()=>{_ = m.Offsets[p];});
            foreach(int o in new[]{-1,int.MinValue,t.Length+1,int.MaxValue}) Assert.Throws<PyRuntimeError>(()=>m.Point(o));
        }
    }
}
