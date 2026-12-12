"""检查真实别名、私有字典无临时写入、异常保真与失败时对象释放。"""
import gc
import sys
import typing
import weakref
import alias_probe


class DictSubclass(dict):
    pass


d = {'__name__': '源模块', 'T': object(), 'p': object(), 'make': object()}
original = d.copy()
seen = []
failure = ValueError('first call')
filename = '包/测试 空格.py'


def evaluate():
    assert d == original
    seen.append(True)
    if len(seen) == 1:
        raise failure
    return d['T']


alias = alias_probe.make(d, '标记', filename, 37, evaluate)
assert type(alias) is typing.TypeAliasType
assert alias.__module__ == '源模块' and alias.__name__ == '标记'
assert d == original and not seen
try:
    alias.__value__
except ValueError as exc:
    assert exc is failure
    frame = exc.__traceback__.tb_next
    assert frame.tb_frame.f_globals is d
    assert frame.tb_frame.f_code.co_name == '标记'
    assert frame.tb_frame.f_code.co_qualname == '标记'
    assert frame.tb_frame.f_code.co_filename == filename and frame.tb_lineno == 37
else:
    raise AssertionError('首次失败未传播')
assert alias.__value__ is alias.__value__ is d['T'] and len(seen) == 2
for invalid in (
    (DictSubclass(d), 'T', filename, 1, evaluate),
    (d, 'A\nB', filename, 1, evaluate),
    (d, '', filename, 1, evaluate),
    (d, 'T', None, 1, evaluate),
    (d, 'T', filename, 0, evaluate),
    (d, 'T', filename, 1, 42),
):
    try:
        alias_probe.make(*invalid)
    except TypeError:
        pass
    else:
        raise AssertionError('非法参数漏放')
assert d == original and len(seen) == 2

# 独立进程中的真实 audit hook：拒绝编译、第一次或第二次 code.replace 均须原样传播。
attempt = ''
replacements = 0


def reject(event, args):
    global replacements
    if event == 'code.__new__':
        replacements += 1
    if ((attempt == 'compile' and event == 'compile')
            or (event == 'code.__new__' and attempt == str(replacements))):
        raise LookupError(attempt)


def failed_construction():
    def target():
        raise AssertionError('构造期求值')
    ref = weakref.ref(target)
    try:
        alias_probe.make(d, 'Alias', filename, 1, target)
    except LookupError as exc:
        assert exc.args == (attempt,)
    else:
        raise AssertionError('拒绝事件未触发')
    return ref


sys.addaudithook(reject)
for attempt in ('compile', '1', '2'):
    replacements = 0
    ref = failed_construction()
    gc.collect()
    assert ref() is None and d == original
attempt = ''
assert alias_probe.make(d, 'Again', filename, 1, lambda: int).__value__ is int
print('alias-template-mechanics-ok')
