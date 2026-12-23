using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyLinkedActiveOriginTests
{
    [Fact]
    public void OnlyAnActualLiveAncestorCountsNotTheSpellingOrRetiredFrame()
    {
        long saved = PyTraceback.CaptureDepth();
        var first = (ModuleExecutionSource)PyTraceback.CreateModuleExecutionSource("same");
        var other = (ModuleExecutionSource)PyTraceback.CreateModuleExecutionSource("same");
        try
        {
            Assert.False(PyTraceback.ContainsActiveModuleExecution(first));
            long outer = PyTraceback.PushFrameWithOrigin("a.py", "<module>", first);
            long nested = PyTraceback.PushFrameWithOrigin("b.py", "<module>", other);
            Assert.True(PyTraceback.ContainsActiveModuleExecution(first));
            Assert.True(PyTraceback.ContainsActiveModuleExecution(other));
            PyTraceback.PopTo(nested);
            Assert.False(PyTraceback.ContainsActiveModuleExecution(other));
            Assert.True(PyTraceback.ContainsActiveModuleExecution(first));
            PyTraceback.PopTo(outer);
            Assert.False(PyTraceback.ContainsActiveModuleExecution(first));
        }
        finally { PyTraceback.PopTo(saved + 1); }
    }
}
