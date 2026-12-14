import sys
import xml.etree.ElementTree as ET

root = ET.parse(sys.argv[1]).getroot()
rows = root.findall('./{*}Results/{*}UnitTestResult')
skips = sorted(r.attrib['testName'] for r in rows if r.attrib['outcome'] == 'NotExecuted')
expected = sorted([
    'RyuPy.Runtime.Tests.PyTraceStateArtifactTests.PinnedRecordsDevPublicAbiProvesNinePreexistingAdditions',
    'RyuPy.Runtime.Tests.PyTraceStateArtifactTests.ProducedAssemblyPreservesEveryBaselinePublicSignature',
    'RyuPy.Runtime.Tests.PyTextDedentInitializationTests.FreshProcessContract',
])
assert skips == expected, skips
passed = [r.attrib['testName'] for r in rows if r.attrib['outcome'] == 'Passed']
arm = sys.argv[2]
assert arm in ('default', 'base', 'trial')
failure = 'RyuPy.Runtime.Tests.PyTraceStateArtifactTests.CompiledLexicalEntryPreservesTheOrdinaryAndProviderContracts'
foreign = 'RyuPy.Runtime.Tests.PyForeignClassBridgeTests.LegacySuperAbiRetainsObjectReturnAndCanonicalizesForeignProxy'
failed = [r for r in rows if r.attrib['outcome'] == 'Failed']
assert foreign in passed
if arm == 'default':
    assert len(passed) == 3837 and not failed
    assert failure in passed
else:
    # Signed type-factory adds two methods to the default profile. This is
    # deliberately a diagnostic, never an authorization to change that profile.
    assert len(passed) == 3841
    assert [r.attrib['testName'] for r in failed] == [failure]
    detail = ''.join(failed[0].itertext())
    assert 'Collections differ' in detail and 'CaptureOwned' in detail, detail
    assert sum(n.startswith('RyuPy.Runtime.Tests.PyOwnedTypeTests.') for n in passed) == 3
    print('::warning::' + arm + ' feature profile FAILS default ABI assertion: ' + failure)
assert len(rows) == len(passed) + len(failed) + len(skips)
print(arm, 'passed', len(passed), 'failed', len(failed), 'known skips', skips)
