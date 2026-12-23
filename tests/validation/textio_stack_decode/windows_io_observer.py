# Test-only Windows observer: prove exact stock failures before correcting fixture sharing.
import hashlib,json,os,pathlib,subprocess,sys,xml.etree.ElementTree as ET
P=pathlib.Path;arm=sys.argv[1];assert arm in ('stock','candidate') and sys.platform=='win32'
root=P.cwd();report=P(os.environ['WORKROOT'])/'reports';report.mkdir(exist_ok=True)
names={
  'RyuPy.Runtime.Tests.PyIOTests.FileEncodingPositionsAppendAndCleanup':'System.IO.File.ReadAllText',
  'RyuPy.Runtime.Tests.PyIOTests.UnbufferedBinaryAndLineBufferedTextExposeWritesBeforeExplicitFlush':'System.IO.File.ReadAllBytes',
}
proj=root/'runtime/RyuPy.Runtime.Tests'
base=['dotnet','test',str(proj),'-c','Release','--filter','FullyQualifiedName~PyIO','--results-directory',str(report)]
def run(tag):
    file=f'{arm}-{tag}.trx';r=subprocess.run([*base,'--logger',f'trx;LogFileName={file}'],timeout=600)
    p=report/file;assert p.is_file(),(r.returncode,file)
    rows=ET.parse(p).findall('.//{*}UnitTestResult')
    assert len(rows)==(23 if arm=='stock' else 27)
    assert all(x.attrib['outcome'] in ('Passed','Failed') for x in rows)
    failures={x.attrib['testName']:x for x in rows if x.attrib['outcome']=='Failed'}
    return r.returncode,failures,len(rows)
code,failures,n=run('original')
assert code==1 and set(failures)==set(names),(code,list(failures),n)
for name,row in failures.items():
    msg=row.findtext('.//{*}ErrorInfo/{*}Message')
    stack=row.findtext('.//{*}ErrorInfo/{*}StackTrace')
    assert 'System.IO.IOException' in msg and 'because it is being used by another process' in msg and names[name] in stack and 'SafeFileHandle' in stack,(name,msg,stack)
print('WINDOWS_EXACT_PREEXISTING_TEST_OBSERVER_FAILURES',arm,n-2,sorted(failures),flush=True)
# Keep product untouched; only three test observer read calls share existing writer.
test=proj/'PyIOTests.cs';original=test.read_bytes();source=original.decode('utf-8')
replacements=[
 ('Call(stream, "flush"); Assert.Equal("猫🎉\\nA", File.ReadAllText(path));','Call(stream, "flush"); Assert.Equal("猫🎉\\nA", ReadSharedText(path));'),
 ('Assert.Equal(new byte[] { 65 }, File.ReadAllBytes(path));','Assert.Equal(new byte[] { 65 }, ReadSharedBytes(path));'),
 ('Assert.Equal("line\\n", File.ReadAllText(path));','Assert.Equal("line\\n", ReadSharedText(path));'),
]
for old,new in replacements:
    assert source.count(old)==1,old
    source=source.replace(old,new)
marker='public class PyIOTests\n{\n'
helpers='''    // Test-only read observer must share an existing writer on Win32.
    private static string ReadSharedText(string path)
    {
        using var file = File.Open(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
        using var reader = new StreamReader(file);
        return reader.ReadToEnd();
    }
    private static byte[] ReadSharedBytes(string path)
    {
        using var file = File.Open(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
        using var output = new MemoryStream();
        file.CopyTo(output);
        return output.ToArray();
    }
'''
assert source.count(marker)==1
try:
    test.write_bytes(source.replace(marker,marker+helpers).encode('utf-8'))
    code,failures,n=run('portable-observer')
    assert code==0 and not failures,(code,list(failures),n)
    print('WINDOWS_PORTABLE_TEST_OBSERVER_ALL_PASS',arm,n,flush=True)
finally:
    test.write_bytes(original)
assert test.read_bytes()==original
subprocess.run(['git','diff','--exit-code','--'],check=True)
assert not subprocess.check_output(['git','status','--porcelain','--untracked-files=no']).strip()
print('WINDOWS_PRODUCT_SOURCE_RESTORED',arm,hashlib.sha256(original).hexdigest(),flush=True)
