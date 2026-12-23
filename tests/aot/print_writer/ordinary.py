"""不改变真实 stdout 的类型化数值、字符串、空行、动态写入和文件流。"""
import io
print(3, False, 1.5, "hello")
print()
f=io.StringIO()
print(9,"word",file=f,sep="|",end="!")
print(f.getvalue())
