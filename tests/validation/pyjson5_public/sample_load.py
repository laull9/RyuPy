import sys
import json5

with open(sys.argv[1], encoding='utf-8') as fp:
    obj = json5.load(fp)
assert obj == {
    'oh': ["we shouldn't forget", 'arrays can have', 'trailing commas too'],
    'this': 'is a multi-line string',
    'delta': 10,
    'hex': 3735928559,
    'finally': 'a trailing comma',
    'here': 'is another',
    'to': float('inf'),
    'while': True,
    'half': 0.5,
    'foo': 'bar',
}
print('sample-loaded', obj)
data = json5.dumps(obj)
print('sample-dumped', data)
assert json5.loads(data) == obj
print('sample-roundtrip', True)
