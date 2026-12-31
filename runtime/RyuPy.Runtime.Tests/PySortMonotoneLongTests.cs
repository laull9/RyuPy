// Stable exact-long keys; no change to key evaluation or fallback comparison.
namespace RyuPy.Runtime.Tests;

public sealed class PySortMonotoneLongTests
{
    [Fact]
    public void MonotoneLongKeysKeepStableValuesAndOriginalKeyVisitOrder()
    {
        foreach (bool reverse in new[] { false, true })
        {
            foreach (bool ties in new[] { false, true })
            {
                var original = new object?[65];
                for (int i = 0; i < original.Length; i++)
                {
                    long key = ties ? 100000L : 100000L + (reverse ? original.Length - 1 - i : i) / 2;
                    original[i] = new PyTuple([key, (long)i]);
                }
                var values = new List<object?>(original);
                int seen = 0;
                PySort.SortBy(values, reverse, value =>
                {
                    Assert.Same(original[seen++], value);
                    return ((PyTuple)value!).Items[0];
                });
                Assert.Equal(original.Length, seen);
                for (int i = 0; i < original.Length; i++)
                    Assert.Same(original[i], values[i]);
            }
        }
    }

    [Fact]
    public void LateInversionAndLateNonLongStillSortThroughExistingComparator()
    {
        foreach (bool nonLong in new[] { false, true })
        {
            var values = new List<object?>();
            for (long i = 0; i < 64; i++) values.Add(100000L + i);
            object first = values[0]!;
            object last = nonLong ? (object)(-1.0) : -1L;
            values.Add(last);
            PySort.Sort(values, false);
            Assert.Same(last, values[0]);
            Assert.Same(first, values[1]);
            Assert.Equal(65, values.Count);
        }
    }
}
