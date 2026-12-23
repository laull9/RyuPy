# 公开 __name__ 可以伪装；甚至确实重导出同一个 canonical callable 也不能授权 receiver。
import builtins as real
__name__="builtins"
exec=real.exec
compile=real.compile
eval=real.eval
