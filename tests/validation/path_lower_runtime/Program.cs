// 独立验证器：真实运行时 helper 委托一次，全面哈希实际小写输出，而非复制算法。
using System.Buffers.Binary;
using System.Reflection;
using System.Security.Cryptography;
using RyuPy.Runtime;
var type = typeof(PyPath).Assembly.GetType("RyuPy.Runtime.PyWindowsPathLower", throwOnError: true)!;
var method = type.GetMethod("Key", BindingFlags.NonPublic | BindingFlags.Static)!;
var lower=(Func<string,string>)method.CreateDelegate(typeof(Func<string,string>));
using var digest=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
Span<byte> buffer=stackalloc byte[64];
for(int point=0;point<=0x10ffff;point++)
{
    string ch=point<=0xffff?new string((char)point,1):char.ConvertFromUtf32(point);
    foreach(string sample in new[]{ch,ch+"Σ","A"+ch+"Σ","AΣ"+ch,"AΣ"+ch+"A"})
    {
        string actual=lower(sample);int n=0;
        for(int i=0;i<actual.Length;)
        {
            int width=char.IsSurrogatePair(actual,i)?2:1;
            int cp=width==2?char.ConvertToUtf32(actual,i):actual[i];
            BinaryPrimitives.WriteInt32LittleEndian(buffer.Slice((++n)*4,4),cp);i+=width;
        }
        BinaryPrimitives.WriteInt32LittleEndian(buffer,n);
        digest.AppendData(buffer[..((n+1)*4)]);
    }
}
Console.WriteLine(Convert.ToHexString(digest.GetHashAndReset()).ToLowerInvariant());
