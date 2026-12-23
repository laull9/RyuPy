# 真值回调重绑fallback后必须第二次读取实际字段，不调用已失效目标。
import gettext
a=gettext.NullTranslations()
events=[]
marker=[]
class Good:
    def gettext(self,message):
        events.append(("good",message))
        return marker
good=Good()
class Redirect:
    def __bool__(self):
        events.append("truth")
        a._fallback=good
        return True
    def gettext(self,message):
        raise AssertionError("stale receiver")
a._fallback=Redirect()
saved=a.gettext
print("second read",saved("now") is marker,a._fallback is good,events)
