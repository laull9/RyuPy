"""交叉保持普通类身份/方法owner与真实原生codec流所有权，不授予特殊布局。"""
import io
import codecs

class Plan:
    import codecs as registry
    names=("utf8","ascii","latin1")
    selected=(name for name in names)
    def open(self,label,raw):
        return self.registry.lookup(label).streamwriter(raw)

plan=Plan()
assert plan.registry is codecs
assert Plan.open.__closure__ is None
method=Plan.open.__get__(plan,Plan)
assert method.__self__ is plan and method.__func__ is Plan.open
assert method.__class__ is type(method)
for label,text in zip(Plan.selected,("字","A","Æ")):
    raw=io.BytesIO()
    wrapper=method(label,raw)
    with wrapper as actual:
        assert actual is wrapper and actual.stream is raw
        assert actual.write(text) is None and raw.getvalue()==text.encode(label)
        close=actual.close
        assert close.__self__ is raw and close==raw.close
    assert raw.closed and wrapper.closed
    print(label,method.__self__ is plan,close.__self__ is raw,raw.closed)
assert list(Plan.selected)==[]
print("owner",method.__func__.__name__,method.__func__ is Plan.open)
