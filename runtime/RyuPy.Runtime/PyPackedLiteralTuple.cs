using System;

namespace RyuPy.Runtime;

/// <summary>Only compiler-signed private literal trees; not registered as a Python callable.</summary>
public static partial class PyOps
{
    private const int PackedLiteralMagic = 0x504c;
    private const int PackedLiteralVersion = 1;
    private const int PackedLiteralMaxPool = 8192;
    private const int PackedLiteralMaxLeaves = 8192;
    private const int PackedLiteralMaxArity = 8192;
    private const int PackedLiteralMaxTuples = 1024;
    private const int PackedLiteralMaxDepth = 8;

    /// <summary>Materializes a fresh standard tuple tree using the canonical existing literal boxes.</summary>
    /// <remarks>
    /// The generated private data format is not an application resource or public wire format.
    /// Validate the complete bounded tree before allocating containers; never alter the pool or
    /// cache a returned tuple. The caller performs the original publication only after return.
    /// </remarks>
    public static object MakePackedLiteralTuple(object?[] pool, string payload)
    {
        if (pool is null || pool.Length == 0 || pool.Length > PackedLiteralMaxPool
            || payload is null || payload.Length < 7
            || payload[0] != PackedLiteralMagic || payload[1] != PackedLiteralVersion)
            throw InvalidPackedLiteral();

        int leaves = payload[2], tuples = payload[3], depth = payload[4];
        if (leaves < 64 || leaves > PackedLiteralMaxLeaves
            || tuples < 1 || tuples > PackedLiteralMaxTuples
            || depth < 1 || depth > PackedLiteralMaxDepth
            || payload.Length != 5 + leaves + 2 * tuples || payload[5] != 0)
            throw InvalidPackedLiteral();

        int cursor = 5, observedLeaves = 0, observedTuples = 0, observedDepth = 0;
        ValidatePackedTuple(pool, payload, ref cursor, 1, ref observedLeaves, ref observedTuples, ref observedDepth);
        if (cursor != payload.Length || observedLeaves != leaves || observedTuples != tuples || observedDepth != depth)
            throw InvalidPackedLiteral();

        cursor = 5;
        return ReadPackedTuple(pool, payload, ref cursor);
    }

    private static InvalidOperationException InvalidPackedLiteral() =>
        new("invalid compiler packed literal tree");

    private static void ValidatePackedTuple(
        object?[] pool, string payload, ref int cursor, int depth,
        ref int leaves, ref int tuples, ref int deepest)
    {
        if (depth > PackedLiteralMaxDepth || ++tuples > PackedLiteralMaxTuples
            || cursor + 1 >= payload.Length || payload[cursor++] != 0)
            throw InvalidPackedLiteral();
        deepest = Math.Max(deepest, depth);
        int arity = payload[cursor++];
        if (arity < 1 || arity > PackedLiteralMaxArity || arity > payload.Length - cursor)
            throw InvalidPackedLiteral();
        for (int i = 0; i < arity; i++)
        {
            if (cursor >= payload.Length) throw InvalidPackedLiteral();
            int token = payload[cursor];
            if (token == 0)
            {
                ValidatePackedTuple(pool, payload, ref cursor, depth + 1, ref leaves, ref tuples, ref deepest);
            }
            else
            {
                cursor++;
                if (++leaves > PackedLiteralMaxLeaves || token > pool.Length || pool[token - 1] is not long)
                    throw InvalidPackedLiteral();
            }
        }
    }

    private static PyTuple ReadPackedTuple(object?[] pool, string payload, ref int cursor)
    {
        cursor++; // validated tuple tag
        int arity = payload[cursor++];
        var items = new object?[arity];
        for (int i = 0; i < arity; i++)
        {
            int token = payload[cursor];
            if (token == 0)
            {
                items[i] = ReadPackedTuple(pool, payload, ref cursor);
            }
            else
            {
                cursor++;
                items[i] = pool[token - 1];
            }
        }
        return new PyTuple(items);
    }
}
