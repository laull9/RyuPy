// list/tuple/sorted 的用户源协议。共享 UnpackEx 的小型用户迭代器工厂，不共享消费者策略。
namespace RyuPy.Runtime.Tests;

public partial class PyUnpackExTests
{
    [Theory]
    [InlineData("list")]
    [InlineData("tuple")]
    [InlineData("sorted")]
    public void MaterializedSequenceChecksSourceHintBeforeNextWithoutUnboundedAllocation(string op)
    {
        int reads = 0;
        int next = 0;
        var cursor = User(() =>
        {
            Assert.Equal(1, reads);
            return next++ < 2 ? (object?)3L : throw new PyStopIteration();
        }, _ => throw new PyAssertionError("do not re-iterate the returned cursor"));
        cursor.Class.SetAttr("__len__", Fn("length", (_, _, _, _) =>
            throw new PyAssertionError("not the original source")));
        var source = User(() => throw new PyAssertionError("not the cursor"), _ => cursor);
        source.Class.SetAttr("__length_hint__", Fn("hint", (_, _, _, _) => { reads++; return long.MaxValue; }));
        object? result = PyOps.CallBuiltin(op, [source], [], []);
        Assert.Equal(new object?[] { 3L, 3L }, PyOps.ToSequence(result));
        Assert.Equal(1, reads);
        Assert.Equal(3, next);
    }
}
