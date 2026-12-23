# 自定义异常描述符与普通字段不同；本切片不放宽异常属性 hook。
class Custom(ValueError):
    @property
    def __notes__(self):
        return ["from getter"]
e = Custom("x")
e.add_note("new")
print(e.__notes__)
