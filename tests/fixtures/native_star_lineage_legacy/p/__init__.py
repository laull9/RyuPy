# 老版本用键成员守卫即可成功；新版本允许父包实体化，不可破坏子模块既有导入结果。
if 'mark' not in globals():
    mark = 71
def seen():
    return mark
