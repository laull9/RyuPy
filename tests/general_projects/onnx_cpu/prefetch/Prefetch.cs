// Linux 实验壳，按已校验的单个普通文件边界预读；主线程独占解析、写入及中断回调。
internal sealed class Prefetch
{
    internal const int Block = 4 << 20;
    private const int Step = 128 << 10;
    private byte[] current = new byte[Block], spare = new byte[Block];
    private int stopped;

    private void Fill(Stream input, byte[] data, int count)
    {
        for (int offset = 0; offset < count;)
        {
            if (Volatile.Read(ref stopped) != 0) return; // 主线程异常退出，丢弃该槽
            int n = input.Read(data, offset, Math.Min(Step, count - offset));
            if (n == 0) throw new EndOfStreamException("载荷文件被截断");
            offset += n;
        }
    }

    internal void Copy(Stream input, Stream output, ulong remaining, Func<bool> interrupted)
    {
        void Check() { if (interrupted()) throw new OperationCanceledException("单文件启动被中断"); }
        Check();
        Fill(input, current, Block); // 仅 size >= 2 * Block
        remaining -= Block;
        int count = Block;
        while (true)
        {
            Check();
            int next = (int)Math.Min(remaining, (ulong)Block);
            Task? pending = next > 0 ? Task.Run(() => Fill(input, spare, next)) : null;
            try
            {
                for (int offset = 0; offset < count; offset += Step)
                {
                    Check();
                    output.Write(current, offset, Math.Min(Step, count - offset));
                }
            }
            catch
            {
                Volatile.Write(ref stopped, 1);
                // 主错误优先；等待并观察同时发生的后台错误，之后才允许释放流。
                try { pending?.GetAwaiter().GetResult(); } catch (Exception) { }
                throw;
            }
            if (pending is null) return;
            pending.GetAwaiter().GetResult();
            (current, spare) = (spare, current);
            count = next;
            remaining -= (uint)next;
        }
    }
}
