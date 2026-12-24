using System;
using System.Threading;
using NuGet.Packaging;
// 仅调用固定SDK自带NuGet实现，不重新实现带签名ZIP哈希，也不声称签名认证。
using var reader = new PackageArchiveReader(args[0]);
Console.WriteLine(reader.GetContentHash(CancellationToken.None));
