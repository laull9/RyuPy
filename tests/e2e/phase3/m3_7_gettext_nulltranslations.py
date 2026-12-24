# 标准库无目录基础类直接对象身份、元数据与原值友好查询。
import gettext
N=gettext.NullTranslations
class Bomb:
    def read(self):
        raise AssertionError("should not read")
a=N(); b=N(fp=Bomb())
m=[]; s={}
print("klass",type(a) is N,isinstance(a,N),a is not b,N.__module__,N.__name__)
print("null",a.gettext(m) is m,a.pgettext(s,m) is m,a.ngettext(m,s,1.0) is m,a.ngettext(m,s,0) is s,a.npgettext(None,m,s,True) is m)
print("state",a.info() is a.info(),a.info() is not b.info(),a.charset() is None,b._parse(Bomb()) is None,a._fallback is None)
a.info()["tag"]=m
a._charset=s
print("metadata",a.info()["tag"] is m,a.charset() is s)
class Count:
    def __eq__(self,other):
        print("eq",other)
        return [True]
print("count",a.ngettext(m,s,Count()) is m)
a.__init__()
print("reset",a._fallback is None,a.charset() is None,a.info()=={})
