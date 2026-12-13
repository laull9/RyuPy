# 独立模块，真实编译并通过独立宿主执行；没有 CP 调用、反射或测试环境变量。
import sys

out = sys.stdout
err = sys.stderr
mode = sys.argv[1]
if mode == "broken":
    try:
        out.buffer.write(b"z" * 24000)
        out.buffer.flush()
    except BrokenPipeError as failure:
        print(type(failure).__name__, failure.errno, failure.strerror, failure.args, file=err)
elif mode == "final":
    out.buffer.write(b"a")
    err.write("saved")
elif mode == "raw":
    out.buffer.write(b"\x00\xc0\xff")
    out.write("text")
    err.buffer.write(b"\x80\x00")
    err.write("owner\n")
elif mode == "boundary":
    out.write("x" * 8190)
    out.write("abcdef")
    out.buffer.write(b"|\x00\xff")
    err.buffer.write(b"\x80\x00")
    err.write("owner\n")
else:
    sys.exit(79)
