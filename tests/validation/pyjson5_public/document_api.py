import sys
import json5

mode = sys.argv[1]
if mode == 'loads':
    obj = json5.loads("{/*note*/ α:0x12, list:[1,.5,], key:'你好',}")
    assert obj == {'α': 18, 'list': [1, 0.5], 'key': '你好'}
    print('loaded', obj)
    duplicate = '{a: 1, a: 2}'
    assert json5.loads(duplicate) == {'a': 2}
    print('duplicate-allowed', json5.loads(duplicate, allow_duplicate_keys=True))
    try:
        json5.loads(duplicate, allow_duplicate_keys=False)
    except ValueError as exc:
        print('duplicate-rejected', type(exc).__name__, str(exc))
    else:
        raise AssertionError('duplicate should fail')
elif mode == 'dumps':
    obj = {'α': ['你好', 18, 0.5, True, None], 'nested': {'x': -3}}
    data = json5.dumps(obj)
    print('dumped', data)
    result = json5.loads(data)
    assert result == obj
    print('reloaded', result)
else:
    raise AssertionError('unknown frozen case')
