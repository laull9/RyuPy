# 无目录fallback链、用户调用、异常身份与重置。无宿主locale读写。
import gettext as language
a=language.NullTranslations()
b=language.NullTranslations()
m=[]; s={}
calls=[]
boom=ValueError("fallback")
class Fallback:
    def gettext(self,message):
        calls.append(("gettext",message))
        return s
    def pgettext(self,context,message):
        calls.append(("pgettext",context,message))
        return m
    def ngettext(self,msgid1,msgid2,n):
        calls.append(("ngettext",n))
        return s
    def npgettext(self,context,msgid1,msgid2,n):
        calls.append(("npgettext",context,n))
        return m
class FalseFallback:
    def __bool__(self):
        calls.append("false truth")
        return False
    def gettext(self,message):
        raise AssertionError("false fallback called")
class Bad:
    def gettext(self,message):
        raise boom
f=Fallback()
a.add_fallback(b);a.add_fallback(f)
saved=a.gettext
print("chain",a._fallback is b,b._fallback is f,saved("one") is s,a.pgettext("c","two") is m,a.ngettext(m,s,4) is s,a.npgettext("c",m,s,8) is m,calls)
a._fallback=FalseFallback()
print("false",saved(m) is m)
a.add_fallback(f)
print("replacement",a._fallback is f,saved("more") is s)
a._fallback=Bad()
try:
    saved(m)
except ValueError as e:
    print("same exception",e is boom)
del a._fallback
try:
    a.gettext(m)
except AttributeError:
    print("missing")
a.__init__()
print("recovered",saved(m) is m,b._fallback is f,calls)
