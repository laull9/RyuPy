"""从官方 UCD15.0.0 生成 Windows lexical Path 专用 Python lower 表。
不改变 str.lower；用固定 CP 的全码点及 Final_Sigma 上下文交叉验证。
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import unicodedata

UPSTREAM = 'https://raw.githubusercontent.com/unicode-org/unicodetools/66a3fa9dbdca3b67053a483d130564eabc5fe095/unicodetools/data/ucd/15.0.0/'
# 官方 Git blob 固定身份，UnicodeData 同仓库既有 SHA256 独立比对。
BLOBS = {
    'UnicodeData.txt': ('ea963a7162ce6e913a9f5a98e940b52181ac68dd', '806e9aed65037197f1ec85e12be6e8cd870fc5608b4de0fffd990f689f376a73'),
    'DerivedCoreProperties.txt': ('8b482b5c10ae424f9f2cbb0847c5614f1976a019', 'd367290bc0867e6b484c68370530bdd1a08b6b32404601b8c7accaf83e05628d'),
    'SpecialCasing.txt': ('08d04fa94219ee703ef313f587e2da03af0c3382', '78b29c64b5840d25c11a9f31b665ee551b8a499eca6c70d770fcad7dd710f494'),
}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--ucd-dir', type=Path, required=True)
parser.add_argument('--output', type=Path)
parser.add_argument('--compare-3.9', dest='compare_3_9', action='store_true')
args = parser.parse_args()
expected = ((3, 9, 25), '13.0.0') if args.compare_3_9 else ((3, 12, 13), '15.0.0')
assert (sys.version_info[:3], unicodedata.unidata_version) == expected
texts, hashes = {}, {}
for name, (blob, pin) in BLOBS.items():
    raw = (args.ucd_dir / name).read_bytes()
    assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() == blob, name
    hashes[name] = hashlib.sha256(raw).hexdigest()
    assert pin is None or hashes[name] == pin, name
    texts[name] = raw.decode('utf-8')

MAX = 0x110000
lower = {}
for line in texts['UnicodeData.txt'].splitlines():
    fields = line.split(';')
    assert len(fields) == 15
    point = int(fields[0], 16)
    if fields[13]:
        lower[point] = (int(fields[13], 16),)
condition = None
for line in texts['SpecialCasing.txt'].splitlines():
    raw = line.split('#',1)[0].strip()
    if not raw:
        continue
    parts = [x.strip() for x in raw.split(';')]
    point = int(parts[0], 16)
    mapping = tuple(int(x,16) for x in parts[1].split())
    special = parts[4]
    if not special:
        if mapping == (point,): lower.pop(point, None)
        else: lower[point] = mapping
    elif special == 'Final_Sigma':
        assert condition is None
        condition = (point,mapping)
    else:
        assert special.split()[0] in ('lt','tr','az'), special
assert condition == (0x3A3,(0x3C2,))
assert {cp:v for cp,v in lower.items() if len(v)!=1} == {0x130:(0x69,0x307)}
properties = bytearray(MAX)
for line in texts['DerivedCoreProperties.txt'].splitlines():
    raw = line.split('#',1)[0].strip()
    if not raw:
        continue
    bounds, prop = [x.strip() for x in raw.split(';')]
    bit = {'Cased':1, 'Case_Ignorable':2}.get(prop)
    if bit is None:
        continue
    points = [int(x,16) for x in bounds.split('..')]
    start, end = points[0], points[-1]
    for cp in range(start,end+1):
        properties[cp] |= bit

differences = [0,0,0,0,0]
examples = []
for point in range(MAX):
    ch = chr(point)
    simple = ''.join(chr(x) for x in lower.get(point,(point,)))
    cased = bool(properties[point] & 1)
    ignorable = bool(properties[point] & 2)
    immediate = cased and not ignorable
    carried = cased or ignorable
    # U+03A3 的前/后上下文取原始字符的有效分类；ignorable 优先于 cased。
    actual = [ch.lower(), (ch+'Σ').lower()[-1], ('A'+ch+'Σ').lower()[-1],
              ('AΣ'+ch).lower()[1], ('AΣ'+ch+'A').lower()[1]]
    model = [simple, 'ς' if immediate else 'σ', 'ς' if carried else 'σ',
             'σ' if immediate else 'ς', 'σ' if carried else 'ς']
    if actual != model:
        for idx,(a,b) in enumerate(zip(actual,model)):
            differences[idx] += a!=b
        if len(examples)<10:
            examples.append(f'U+{point:04X}')
if not args.compare_3_9:
    assert not any(differences), (differences,examples)

def runs(items):
    result=[]
    for cp,value in items:
        if result and result[-1][1]+1==cp and result[-1][2]==value:
            result[-1]=(result[-1][0],cp,value)
        else:
            result.append((cp,cp,value))
    return result

lower_rows=runs((cp,seq[0]-cp) for cp,seq in sorted(lower.items()) if len(seq)==1)
prop_rows=runs((cp,bit) for cp,bit in enumerate(properties) if bit)
print(json.dumps({'python':sys.version.split()[0],'unicode':unicodedata.unidata_version,
                  'verified_codepoints':MAX,'checks_per_point':5,'differences':differences,
                  'version_examples':examples,'rows':[len(lower_rows),len(prop_rows)],'sha256':hashes},
                 sort_keys=True))
if args.output:
    assert not args.compare_3_9
    lines=['// 官方固定 UCD15.0.0 默认小写与 Final_Sigma 属性；不用于全局 str.lower。',
           '// 生成 tests/generate_windows_path_lower.py；许可 third_party/unicode/15.0.0/LICENSE.txt。',
           '// 源 SHA256：']
    lines += [f'// {name} {h}' for name,h in hashes.items()]
    lines += ['namespace RyuPy.Runtime;', '',
              'internal static class PyWindowsPathLowerTables', '{']
    for name,rows in [('LowerDelta',lower_rows),('CaseProperties',prop_rows)]:
        lines.append(f'    internal static readonly int[] {name} = [')
        for i in range(0,len(rows),4):
            lines.append('        '+', '.join(f'0x{a:X}, 0x{b:X}, {v}' for a,b,v in rows[i:i+4])+',')
        lines.append('    ];')
    lines.append('}')
    assert len(lines)<=600
    args.output.write_text('\n'.join(lines)+'\n',encoding='utf-8')
