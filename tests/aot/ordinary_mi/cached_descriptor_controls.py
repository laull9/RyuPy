"""不含包专名的跨模块缓存描述符：不同臂的同名结果、实例缓存、异常重试及类完成后的别名。"""
ROOT = """from functools import cached_property as store
class Origin:
    def __init__(self):
        self.calls = []
        self.tries = 0
    @store
    def fragile(self):
        self.tries += 1
        if self.tries == 1:
            raise ValueError('again')
        return None
"""
ARM = """from seed import Origin as Head
from functools import cached_property as memo
class {name}(Head):
    @memo
    def data(self):
        self.calls.append('{side}')
        return [self, '{side}', len(self.calls)]
"""
JOIN = """from row_impl import Row as A
from col_impl import Column as B
class Panel({order}):
    pass
"""
ENTRY = """from result import Panel
from seed import Origin
from row_impl import Row
from col_impl import Column
p=Panel()
q=Panel()
print('descriptor',Panel.data.attrname,Panel.data is Row.data,Panel.data is Column.data,Panel.data.__get__(None,Panel) is Panel.data)
print('before','data' in p.__dict__, 'data' in q.__dict__)
first=p.data
separate=q.data
print('receivers', first[0] is p, separate[0] is q, first is not separate, p.data is first, first[1], first[2], len(p.calls),len(q.calls))
p.data='manual'
print('manual',p.data,Panel.data.__get__(p),len(p.calls))
del p.data
second=p.data
print('again',second is not first, second[0] is p,second[2], q.data is separate,len(q.calls))
p.__dict__['data']=None
print('dict override',p.data is None,Panel.data.__get__(p) is None)
del p.__dict__['data']
third=p.data
print('dict retry',third[2],len(p.calls))
Origin.later=Origin.fragile
print('alias',Origin.later is Origin.fragile,Panel.later.attrname)
try:
    p.later
except ValueError as exc:
    print('error',str(exc),p.tries,'fragile' in p.__dict__,'later' in p.__dict__)
print('cached none',p.later is None,p.fragile is None,p.tries,'fragile' in p.__dict__,'later' in p.__dict__)
"""
def graph(case):
    if case not in ('forward','inverse','live_decoy','duplicate','not_stdlib'):raise ValueError(case)
    out=dict(seed=ROOT,row_impl=ARM.format(name='Row',side='left'),
             col_impl=ARM.format(name='Column',side='right'),
             result=JOIN.format(order='B,A' if case=='inverse' else 'A,B'),entry=ENTRY)
    if case in ('live_decoy','duplicate','not_stdlib'):
        out['row_impl']='from seed import Origin as Head\nclass Row(Head): pass\n'
        out['col_impl']='from seed import Origin as Head\nclass Column(Head): pass\n'
    if case=='live_decoy':
        out['entry']="from result import Panel\nprint('value',Panel().data)\n"
        out['seed']="from functools import cached_property as memo\nimport switch\nprint('module entered')\nclass Origin:\n    @memo\n    def data(self): return 8\n"
        out['switch']=("import seed\nfrom functools import cached_property as real\n"
                       "def decoy(f):\n    print('decoy called')\n    return real(f)\nseed.memo=decoy\n")
    if case=='not_stdlib':
        out['seed']="from other import cached_property as memo\nclass Origin:\n    @memo\n    def data(self): return 8\n"
        out['other']="from functools import cached_property as real\ndef cached_property(f):\n    print('other called')\n    return real(f)\n"
        out['entry']="from result import Panel\nprint('value',Panel().data)\n"
    if case=='duplicate':
        out['seed']="from functools import cached_property as memo\nclass Origin:\n    @memo\n    def one(self): return 9\n    two=one\n"
        out['entry']="try:\n    import result\nexcept Exception as exc:\n    print(type(exc).__name__,str(exc))\n    print(type(exc.__cause__).__name__,str(exc.__cause__))\n"
    return out
def output(case,version):
    if case=='live_decoy':return b'module entered\ndecoy called\nvalue 8\n'
    if case=='not_stdlib':return b'other called\nvalue 8\n'
    if case=='duplicate':
        inner="Cannot assign the same cached_property to two different names ('one' and 'two')."
        return (("RuntimeError Error calling __set_name__ on 'cached_property' instance 'two' in 'Origin'\nTypeError "+inner+"\n") if version=='39' else ("TypeError "+inner+"\nNoneType None\n")).encode()
    left=case=='forward'
    return (f'descriptor data {left} {not left} True\nbefore False False\n'
            f'receivers True True True True {"left" if left else "right"} 1 1 1\n'
            'manual manual manual 1\nagain True True 2 True 1\ndict override True True\n'
            'dict retry 3 3\nalias True fragile\nerror again 1 False False\ncached none True True 2 True False\n').encode()
