// 构建期流式压缩私有归档；压缩器不进入交付程序。
using System.IO;
using System.IO.Compression;
using var input = File.OpenRead("payload.raw");
using var output = File.Create("payload.br");
using var compressor = args switch
{
    [] => new BrotliStream(output, CompressionLevel.Optimal),
    ["balanced"] => new BrotliStream(output, new BrotliCompressionOptions { Quality = 6 }),
    _ => throw new System.ArgumentException("不支持的单文件压缩档位")
};
input.CopyTo(compressor);
