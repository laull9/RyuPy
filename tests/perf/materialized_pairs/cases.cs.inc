    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void SplitPairAndScalarRemainDistinctInEitherPosition(bool first)
    {
        static string Split() => PyUnicodePoints.FromPoints("\0\ud800\0\udc00");
        PyTuple Key(string s) => first ? new PyTuple([s, "x"]) : new PyTuple(["x", s]);
        var dict = new PyDict();
        var scalar = Key("\U00010000");
        var split = Key(Split());
        Assert.False(PyHash.Equal(scalar, split));
        foreach (var tuple in new[] { scalar, split })
        {
            Assert.Equal(PyHash.Of(tuple), PyHash.TwoStringTupleHash((string)tuple.Items[0]!, (string)tuple.Items[1]!));
            Assert.True(PyRecordsIncrement.TryMaterialized(dict, tuple));
        }
        Assert.Equal(2, dict.Count);
        long version = dict.Version;
        Assert.True(PyRecordsIncrement.TryMaterialized(dict, Key(Split())));
        Assert.Equal(version, dict.Version);
        Assert.Same(scalar, dict.Keys.First());
        Assert.Same(split, dict.Keys.Last());
        Assert.Equal(1L, dict.Get(Key("\U00010000")));
        Assert.Equal(2L, dict.Get(Key(Split())));
    }

    [Fact]
    public void RawTupleMutationDoesNotSilentlySkipEqualityInTheSameBucket()
    {
        var dict = new PyDict();
        var stored = new PyTuple(["a", "x"]);
        Assert.True(PyRecordsIncrement.TryMaterialized(dict, stored));
        var query = new PyTuple(["a", "x"]);
        int calls = 0;
        var cls = new PyClass("Replacement");
        cls.SetAttr("__eq__", PyNativeFunctions.CreateVariadic("eq", args =>
        {
            calls++;
            Assert.Equal("a", args[1]);
            return true;
        }));
        stored.Items[0] = new PyInstance(cls);
        long version = dict.Version;
        Assert.False(PyRecordsIncrement.TryMaterialized(dict, query));
        Assert.Equal(0, calls);
        Assert.Equal(1L, dict.Entries().Single().Value);
        dict.Set(query, PyOps.Binary(PyOps.Add, dict.GetOrDefault(query, 0L)!, 1L));
        Assert.Equal(2, calls);
        Assert.Equal(2L, dict.Entries().Single().Value);
        Assert.Equal(version, dict.Version);
        Assert.Same(stored, dict.Keys.Single());
    }

    [Fact]
    public void UnvisitedMutatedTupleCannotRunHashDuringFastInsertCompaction()
    {
        var dict = new PyDict();
        var resident = new PyTuple(["a", "x"]);
        dict.Set(resident, 1L);
        for (int i = 0; i < 40; i++) dict.Set(new PyTuple([i.ToString(), "q"]), 1L);
        for (int i = 0; i < 40; i++) dict.Delete(new PyTuple([i.ToString(), "q"]));
        Assert.True(PyRecordsIncrement.TryMaterialized(dict, resident));
        var cls = new PyClass("ObservedHash");
        int hashes = 0;
        cls.SetAttr("__hash__", PyNativeFunctions.CreateVariadic("hash", _ => { hashes++; return 1L; }));
        resident.Items[0] = new PyInstance(cls);
        long version = dict.Version;
        Assert.False(PyRecordsIncrement.TryMaterialized(dict, new PyTuple(["b", "y"])));
        Assert.Equal(0, hashes);
        Assert.Equal(version, dict.Version);
        Assert.Same(resident, dict.Keys.Single());
    }

    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    [InlineData(2)]
    public void ReentrantFallbackKeepsBothEqualityStepsAndExceptionOrder(int failAt)
    {
        static (int Calls, long Version, long Value) Run(bool guarded, int failAt)
        {
            var dict = new PyDict();
            var stored = new PyTuple(["a", "x"]);
            var query = new PyTuple(["a", "x"]);
            var before = new PyTuple(["old", "y"]);
            var after = new PyTuple(["new", "z"]);
            dict.Set(stored, 0L);
            dict.Set(before, 10L);
            if (guarded) Assert.True(PyRecordsIncrement.TryMaterialized(dict, query));
            else dict.Set(query, 1L);
            int calls = 0;
            var error = new PyValueError("observer");
            var cls = new PyClass("Reentrant");
            cls.SetAttr("__eq__", PyNativeFunctions.CreateVariadic("eq", _ =>
            {
                if (++calls == 1)
                {
                    dict.Delete(before);
                    dict.Set(after, 11L);
                }
                if (calls == failAt) throw error;
                return true;
            }));
            stored.Items[0] = new PyInstance(cls);
            if (guarded)
            {
                Assert.False(PyRecordsIncrement.TryMaterialized(dict, query));
                Assert.Equal(0, calls);
                Assert.Same(before, dict.Keys.Last());
            }
            void Ordinary() => dict.Set(query, PyOps.Binary(PyOps.Add, dict.GetOrDefault(query, 0L)!, 1L));
            if (failAt == 0) Ordinary();
            else Assert.Same(error, Assert.Throws<PyValueError>(Ordinary));
            Assert.Equal(2, dict.Count);
            Assert.Same(stored, dict.Keys.First());
            Assert.Same(after, dict.Keys.Last());
            return (calls, dict.Version, Assert.IsType<long>(dict.Entries().First().Value));
        }

        var ordinary = Run(false, failAt);
        Assert.Equal((failAt == 0 ? 2 : failAt, 4L, failAt == 0 ? 2L : 1L), ordinary);
        Assert.Equal(ordinary, Run(true, failAt));
    }
