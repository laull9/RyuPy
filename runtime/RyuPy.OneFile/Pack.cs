// 构建期流式压缩私有归档；压缩器不进入交付程序。
using System.IO;
using System.IO.Compression;
// 常规发布由 driver 通过管道传入；原有文件入口保留给独立的归档重建验收。
bool piped = args.Length > 0 && args[0] == "--stdin";
using Stream input = piped ? System.Console.OpenStandardInput() : File.OpenRead("payload.raw");
using var output = File.Create("payload.br");
using var compressor = (piped ? args[1..] : args) switch
{
    [] => new BrotliStream(output, CompressionLevel.Optimal),
    ["balanced"] => new BrotliStream(output, new BrotliCompressionOptions { Quality = 6 }),
    _ => throw new System.ArgumentException("不支持的单文件压缩档位")
};
input.CopyTo(compressor);
