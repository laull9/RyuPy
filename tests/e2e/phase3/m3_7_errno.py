# 同一脚本在每个宿主与该平台的 CPython 比；不能用 Linux 的 alias 规则替代 Winsock。
import errno
from errno import errorcode
import errno as again

for name in ("EPIPE", "EEXIST", "EACCES", "EDEADLK", "EDEADLOCK", "EAGAIN",
             "EWOULDBLOCK", "WSAEWOULDBLOCK", "EOPNOTSUPP", "ENOTSUP", "EQFULL"):
    value = getattr(errno, name, None)
    print(name, value, errorcode.get(value))

print(list(errorcode.items()))
print(again is errno, errorcode is again.errorcode)
try:
    from errno import E_UNKNOWN_RYUPY_TEST
except ImportError:
    print("missing import")
try:
    print(errno.E_UNKNOWN_RYUPY_TEST)
except AttributeError:
    print("missing attribute")
try:
    print(errorcode[999999])
except KeyError:
    print("missing key")

saved = errno.EPIPE
errno.EPIPE = -1
print(again.EPIPE, errorcode[saved])
errorcode[saved] = "changed"
print(again.errorcode[saved])
