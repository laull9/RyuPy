# 只比较定义结束后的公开绑定和真实逃逸类；回调内的观察由实例函数记录。
import subject

assert subject.events == [
    ('old', True, True), ('old-error', True, True),
    ('missing', True, True), ('missing-error', True),
    ('ok', True, True), ('decorator', True, True),
]
assert subject.Visible == 'replacement'
assert subject.kept[0] is not subject.kept[2]
for cls in subject.kept:
    assert cls.ident(None) is cls
print('class cell, inherited hook and decorator order')
