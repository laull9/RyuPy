"""普通四源码 C3：仅根在相同活动执行中已发布才允许回读；CPython 是外部对照。"""

ROOT = """class Origin:
    def path(self):
        return 'origin'
"""
ARM = """from source_root import Origin as Captured
{before}
class {name}(Captured):
    def path(self):
        return '{kind}/' + super().path()
{after}
"""
COLLECT = """from source_left import {left} as L
from source_right import {right} as R
print('distinct', L is not R)
class Join(L, R):
    pass
base = L.__bases__[0]
print('order', R.__bases__[0] is base, Join.__bases__ == (L,R), Join.__mro__ == (Join,L,R,base,object))
print('call', Join().path())
"""
FINAL = b"distinct True\norder True True True\ncall left/right/origin\n"
REJECTION = b"linked diamond requires exact committed classes from current compiled module executions"

# 各拒绝都核对最后一个已发生的副作用，避免将任意更早错误算作身份拒绝。
CASES = {
    "same_spelling": (b"", None),
    "active_published_root": (b"root visible\n", None),
    "captured_after_complete": (b"root binding replaced True\n", None),
    "unbound_active_capture": (b"root visible\nroot binding replaced True\n", b"root visible\nroot binding replaced True\n"),
    "deleted_active_capture": (b"root visible\nroot binding removed\n", b"root visible\nroot binding removed\n"),
    "deleted_by_owner": (b"root visible\nroot binding removed\n", b"root visible\nroot binding removed\n"),
    "unfinished_arm": (b"arm visible\n", b"arm visible\ndistinct True\n"),
    "expired_ancestor": (b"saved arms\nfirst failed\nfresh True True\n", b"saved arms\nfirst failed\nfresh True True\ndistinct True\n"),
    "old_slot_after_retry": (b"first failed\nfresh True\n", b"first failed\nfresh True\n"),
}

def graph(case):
    if case not in CASES:
        raise ValueError(case)
    left, right = (("Twin","Twin") if case == "same_spelling" else ("Row","Column"))
    before = after = ""
    root = ROOT
    entry = "import source_join\n"
    extra = {}
    if case in ("active_published_root","unbound_active_capture","deleted_active_capture","deleted_by_owner"):
        root += "print('root visible')\nimport source_join\n"
        entry = "import source_root\n"
    if case in ("unbound_active_capture","captured_after_complete"):
        # 保存后进行重绑。已完成模块可以用捕获值；在途模块要求当前公开绑定仍是实物。
        extra["distinct_origin"] = "class Origin: pass\n"
        before = ("import source_root, distinct_origin\nsource_root.Origin = distinct_origin.Origin\n"
                  "print('root binding replaced', source_root.Origin is not Captured)")
        after = "source_root.Origin = Captured"
    if case == "deleted_active_capture":
        before = "import source_root\ndel source_root.Origin\nprint('root binding removed')"
        after = "source_root.Origin = Captured"
    if case == "deleted_by_owner":
        root = "def drop_root():\n    global Origin\n    del Origin\n" + root
        before = "import source_root\nsource_root.drop_root()\nprint('root binding removed')"
        after = "source_root.Origin = Captured"
    if case == "unfinished_arm":
        after = "print('arm visible')\nimport source_join"
        entry = "import source_left\n"
    if case in ("expired_ancestor","old_slot_after_retry"):
        extra["state"] = "first = True\nsaved = None\n"
        root = "import state\n" + ROOT + "if state.first:\n    state.saved = Origin\n    state.first = False\n"
        if case == "expired_ancestor":
            root += "    import source_left,source_right\n    print('saved arms')\n"
        root += "    raise ValueError('retry')\n"
        entry = ("import state\ntry:\n    import source_root\nexcept ValueError:\n"
                 "    print('first failed')\nimport source_root\n")
        if case == "expired_ancestor":
            entry += "from source_left import Row as Old\nprint('fresh', state.saved is not source_root.Origin,Old.__bases__[0] is state.saved)\n"
        else:
            entry += "print('fresh', state.saved is not source_root.Origin)\nsource_root.Origin=state.saved\n"
        entry += "import source_join\n"
    return dict(entry=entry, source_root=root,
                source_left=ARM.format(name=left,kind="left",before=before,after=after),
                source_right=ARM.format(name=right,kind="right",before="",after=""),
                source_join=COLLECT.format(left=left,right=right), **extra)
