"""直接观察锁定发行源码的真实 wrapper，不替代 traceback，也不修改原文件。"""
import dis
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile
import types

DIGEST = 'a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def measure(dist):
    need(sys.implementation.name == 'cpython' and sys.version_info[:3] in [(3, 9, 25), (3, 12, 13)]
         and sys.gettrace() is None and 'pyparsing' not in sys.modules, '需要独立 CPython')
    need(sha256(dist.read_bytes()).hexdigest() == DIGEST, '归档')
    package = dist.parent.parent / 'pyparsing-3.1.2/pyparsing-3.1.2/pyparsing'
    originals = {}
    with tarfile.open(dist, 'r:gz') as z:
        for info in z.getmembers():
            if info.isfile() and info.name.startswith('pyparsing-3.1.2/pyparsing/') and info.name.endswith('.py'):
                path = package / info.name.split('/', 2)[2]
                need(path not in originals and path.resolve(strict=True) == path, '源文件路径')
                originals[path] = z.extractfile(info).read()
    def verify():
        need(set(originals) == set(package.rglob('*.py'))
             and all(p.read_bytes() == b for p, b in originals.items()), '源码变化')
    verify()
    sys.path.insert(0, str(package.parent))
    import pyparsing.core as core
    source = package / 'core.py'
    trim = core._trim_arity
    need(Path(core.__file__) == source == Path(trim.__code__.co_filename)
         and trim.__code__.co_firstlineno == 269, '函数来源')
    code, = [k for k in trim.__code__.co_consts if isinstance(k, types.CodeType) and k.co_name == 'wrapper']
    instructions = {op.offset: op for op in dis.get_instructions(code)}
    deletion, = [op for op in instructions.values() if op.opname == 'DELETE_FAST' and op.argval == 'tb']
    need(code.co_firstlineno == 289 and deletion.starts_line == 307 and 'tb' not in code.co_cellvars
         and {'te', 'tb'} <= set(code.co_varnames), '不是目标裸局部')
    events = []
    pending = set()

    def trace(frame, event, arg):
        if frame.f_code is not code:
            return None
        frame.f_trace_opcodes = True
        if event == 'opcode':
            if frame in pending:
                pending.remove(frame)
                need('tb' not in frame.f_locals and 'te' in frame.f_locals, '删除只作用于 tb')
            op = instructions[frame.f_lasti]
            if op.opname == 'DELETE_FAST' and op.argval in ('tb', 'te'):
                if op.argval == 'tb':
                    local = frame.f_locals
                    need(type(local['te']) is TypeError and local['te'].__traceback__ is local['tb']
                         and local['tb'] is not None, '不是实际 traceback')
                    pending.add(frame)
                events.append(op.argval)
        return trace

    calls = []
    def unary(token):
        calls.append(token)
        return token

    def fail_type(*args):
        raise TypeError('inside')

    def fail_key(*args):
        raise KeyError('missing')

    def expect(func, error, message):
        wrapped = trim(func)
        try:
            wrapped(1, 2, 3)
        except Exception as exc:
            need(type(exc) is error and exc.args == (message,), exc)
        else:
            raise ValueError('用户异常被吞掉')

    wrapped = trim(unary)
    need(wrapped.__code__ is code, '函数身份')
    sys._getframe().f_trace_opcodes = True  # 3.12 需先在活动帧启用逐指令事件。
    sys.settrace(trace)
    try:
        need(wrapped(1, 2, 3) == 3 and calls == [3] and events == ['tb', 'te'] * 2, '首次探测')
        need(wrapped(4, 5, 6) == 6 and calls == [3, 6] and events == ['tb', 'te'] * 2, '缓存')
        expect(fail_type, TypeError, 'inside')
        need(events == ['tb', 'te'] * 3, '函数主体 TypeError 不重试')
        expect(fail_key, KeyError, 'missing')
        need(events == ['tb', 'te'] * 3 and not pending, 'KeyError 不进入处理器')
    finally:
        sys.settrace(None)
        sys._getframe().f_trace_opcodes = False
    verify()
    return {'sha256': sha256(originals[source]).hexdigest(), 'line': deletion.starts_line,
            'delete_fast': events, 'calls': calls, 'errors': ['TypeError', 'KeyError']}


if __name__ == '__main__':
    print(json.dumps(measure(Path(sys.argv[1]))))
