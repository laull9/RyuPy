# 实例普通单继承：继承回调必须看到已填原类，不能看到提前发布的子类。
events = []
kept = []
old = object()
Visible = old

class Base:
    def __init_subclass__(cls):
        kept.append(cls)
        if cls.mode == 'missing':
            try:
                ignored = Missing
            except NameError:
                events.append((cls.mode, cls.ident(None) is cls, True))
        else:
            events.append((cls.mode, cls.ident(None) is cls, Visible is old))
        if cls.mode != 'ok':
            raise ValueError('stop')
        return 123

def replace(cls):
    events.append(('decorator', cls.ident(None) is cls, Visible is old))
    return 'replacement'

try:
    @replace
    class Visible(Base):
        mode = 'old'
        def ident(self):
            return __class__
except ValueError:
    events.append(('old-error', Visible is old, kept[0].ident(None) is kept[0]))

try:
    @replace
    class Missing(Base):
        mode = 'missing'
        def ident(self):
            return __class__
except ValueError:
    try:
        ignored = Missing
    except NameError:
        events.append(('missing-error', kept[1].ident(None) is kept[1]))

@replace
class Visible(Base):
    mode = 'ok'
    def ident(self):
        return __class__
    def __init_subclass__(cls):
        raise ValueError('own hook is not inherited yet')
