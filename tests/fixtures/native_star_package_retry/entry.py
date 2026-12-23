# 第一次失败时来源已缓存；新包实例重试不能回写旧字典或伪造热子模块的父挂接。
import sys
import journal
try:
    import neb
except AttributeError as error:
    print(str(error))
old = journal.attempts[0]
src = sys.modules['neb.table']
print('neb' in sys.modules,old['_private'],old['tail'],old['table'] is src)
src.__all__ = ['tail','_private','tail']
import neb
print(len(journal.attempts),neb.space() is journal.attempts[1],neb.space() is old)
print(neb.tail,neb._private,neb.alias,old['tail'],'table' in neb.space(),neb.joined is sys.modules['neb.joined'])
