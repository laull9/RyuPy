"""双版 CP 的完整发行包；Python 源没有裁切。跟踪真实包首个类的元数据与发布顺序。"""
import json
import pickle
from pathlib import Path
import sys
import typing


def need(flag, reason):
    if not flag:
        raise ValueError(reason)


def main(package):
    need(__debug__ and 'pyparsing' not in sys.modules and sys.gettrace() is None, '非独立 CP')
    path = str(package / '__init__.py')
    seen = []
    records = []
    position = []

    def trace(frame, event, arg):
        if frame.f_code.co_filename != path or frame.f_code.co_name != '<module>':
            return
        if event == 'line' and frame.f_lineno in (99, 123, 125, 129, 134, 136, 137):
            scope = frame.f_globals
            need(scope is vars(sys.modules['pyparsing']) and scope['NamedTuple'] is typing.NamedTuple,
                 '原始 typing 根')
            position.append(list(scope).index('NamedTuple'))
            seen.append(frame.f_lineno)
            if frame.f_lineno == 99:
                need('version_info' not in scope, '类不可早发')
            else:
                records.append(scope['version_info'])
            if frame.f_lineno == 123:
                need('__version_info__' not in scope, '实例不可早发')
            if frame.f_lineno == 125:
                need('__version__' not in scope and type(scope['__version_info__']) is records[0], '版本缓存时机')
            if frame.f_lineno >= 129:
                need(scope['__version__'] == '3.1.2', '星号前已产生版本')
        return trace

    sys.path.insert(0, str(package.parent))
    sys.settrace(trace)
    try:
        import pyparsing as p
    finally:
        sys.settrace(None)
    need(p.__file__ == path and seen == [99, 123, 125, 129, 134, 136, 137] and len(set(position)) == 1,
         ('行序与来源', seen, position))
    cls = p.version_info
    need(len(records) == 6 and all(t is cls for t in records), '前缀建立了唯一类')
    need(cls.__bases__ == (tuple,) and len(cls.__orig_bases__) == 1
         and cls.__orig_bases__[0] is typing.NamedTuple, '具名元组根')
    need(cls._fields == ('major', 'minor', 'micro', 'releaselevel', 'serial'), '字段')
    prop = cls.__version__
    need(type(prop) is property and prop.fget.__globals__ is vars(p) and prop.fget.__code__.co_firstlineno == 106,
         '原始属性')
    need(cls.__str__.__globals__ is vars(p) and cls.__repr__.__globals__ is vars(p)
         and cls.__str__.__code__.co_firstlineno == 116 and cls.__repr__.__code__.co_firstlineno == 119,
         '原始显示方法')
    outcome = []
    for level, serial, version in [('final', 1, '3.1.2'), ('candidate', 4, '3.1.2rc4'), ('beta', 7, '3.1.2b7')]:
        value = p.__version_info__ if level == 'final' else cls(3, 1, 2, level, serial)
        fields = (3, 1, 2, level, serial)
        expected = f"pyparsing.version_info(major=3, minor=1, micro=2, releaselevel={level!r}, serial={serial})"
        text = f'pyparsing {version} / 06 Mar 2024 07:08 UTC'
        need(len(value) == 5 and value.__getnewargs__() == fields and tuple(value) == fields
             and list(value._asdict()) == list(cls._fields), '序列布局')
        need(value.__version__ == version and str(value) == text and repr(value) == expected,
             '属性、str、repr')
        copy = pickle.loads(pickle.dumps(value, protocol=4))
        need(type(copy) is cls and copy == value and tuple(json.loads(json.dumps(value))) == fields,
             '序列化回读')
        outcome.append((version, text, expected, fields))
    p.__version_time__ = 'changed'
    need(str(p.__version_info__) == 'pyparsing 3.1.2 / changed', '后续方法必须读活全局')
    p.NamedTuple = p.core.ParserElement.DebugActions
    need(p.version_info is cls and cls.__orig_bases__[0] is typing.NamedTuple
         and cls(3, 1, 2, 'final', 1) == p.__version_info__, '后续重绑不得改变既有类')
    print(json.dumps({'lines': seen, 'position': position[0], 'records': outcome}))


if __name__ == '__main__':
    main(Path(sys.argv[1]))
