using System.Reflection;
using System.Security.Cryptography;
using System.Text;

if (args.Length != 4) throw new Exception("need test dll, default, feature stock, feature trial");
var tests = Assembly.LoadFrom(Path.GetFullPath(args[0]));
var method = tests.GetType("RyuPy.Runtime.Tests.PyTraceStateArtifactTests", true)!
    .GetMethod("PublicAbi", BindingFlags.Static | BindingFlags.NonPublic)!;
string[] Read(string path)
{
    var entries = (string[])method.Invoke(null, [path])!;
    Array.Sort(entries, StringComparer.Ordinal);
    if (entries.Length == 0 || entries.Distinct().Count() != entries.Length)
        throw new Exception("missing/duplicate public signatures");
    var digest = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(string.Join("\n", entries))));
    Console.WriteLine($"{path} {entries.Length} {digest}");
    return entries;
}
var normal = Read(args[1]);
var stock = Read(args[2]);
var trial = Read(args[3]);
if (!stock.SequenceEqual(trial)) throw new Exception("feature ABI changed");
var expected = new[] {
    "M:RyuPy.Runtime.PyLexicalClassFactory:CaptureOwnedTypeCall:150:[0;0;2](Object,Int64)->Object:",
    "M:RyuPy.Runtime.PyLexicalClassFactory:PrepareOwned:150:[0;0;4](String,Object[],Object[],Int64)->Object:",
};
foreach (var line in stock.Except(normal)) Console.WriteLine("+ " + line);
foreach (var line in normal.Except(stock)) Console.WriteLine("- " + line);
if (normal.Except(stock).Any() || !stock.Except(normal).SequenceEqual(expected))
    throw new Exception("unexpected profile difference");
Console.WriteLine("default → stock: two pre-existing methods; stock → trial: no public ABI change");
