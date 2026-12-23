// 只在 B 的故障注入工程编译。强制读、写同时失败，并证明离开 Copy 后无后台操作。
internal static class Fault
{
    sealed class Model(bool readerError, bool writerError, bool cancel) : Stream
    {
        volatile int n;
        internal readonly ManualResetEventSlim Started = new(), Release = new(), Left = new();
        internal readonly IOException Input = new("source"), Output = new("sink");
        internal readonly int Caller = Environment.CurrentManagedThreadId;
        internal bool Interrupted()
        {
            if (Caller != Environment.CurrentManagedThreadId) throw new Exception("worker callback");
            if (!cancel || n < Prefetch.Block) return false;
            // 在任务调度后的首次写之前打断（Copy 还会在调度前检查一次）。
            if (++checks < 2) return false;
            Sync();
            return true;
        }
        int checks;
        void Sync()
        {
            if (!Started.Wait(5000)) throw new Exception("missing read");
            Release.Set();
        }
        public override int Read(byte[] data, int offset, int count)
        {
            if (n >= Prefetch.Block && !Left.IsSet)
            {
                try
                {
                    if (Caller == Environment.CurrentManagedThreadId) throw new Exception("not worker");
                    Started.Set();
                    if (!Release.Wait(5000)) throw new Exception("missing sink");
                    if (readerError) throw Input;
                }
                finally { Left.Set(); }
            }
            n += count;
            return count;
        }
        public override void Write(byte[] data, int offset, int count)
        {
            if (Caller != Environment.CurrentManagedThreadId) throw new Exception("parallel write");
            Sync();
            if (writerError) throw Output;
        }
        public override bool CanRead => true;
        public override bool CanWrite => true;
        public override bool CanSeek => false;
        public override long Length => throw new NotSupportedException();
        public override long Position { get => throw new NotSupportedException(); set => throw new NotSupportedException(); }
        public override void Flush() { }
        public override long Seek(long n, SeekOrigin origin) => throw new NotSupportedException();
        public override void SetLength(long n) => throw new NotSupportedException();
    }
    internal static void Test()
    {
        foreach (var (read, write, cancel) in new[] { (true,false,false), (false,true,false), (true,true,false), (true,false,true) })
        {
            using var model = new Model(read, write, cancel);
            try
            {
                new Prefetch().Copy(model, model, 2 * Prefetch.Block, model.Interrupted);
                throw new Exception("fault missing");
            }
            catch (Exception ex) when (cancel ? ex is OperationCanceledException : ReferenceEquals(ex, write ? model.Output : model.Input)) { }
            if (!model.Left.IsSet) throw new Exception("worker not joined");
        }
    }
}
