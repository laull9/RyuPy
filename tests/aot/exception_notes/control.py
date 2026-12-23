# 普通异常与方法路径对照、外部同名类不得成为原生异常。
class Other:
    def add_note(self, text):
        return "user:" + text

other = Other()
print(other.add_note("n"), hasattr(other, "__notes__"))
print("ordinary", [1,2][0], sum((1,2,3)), str(ValueError("unchanged")))
try:
    raise ValueError("failure")
except ValueError as error:
    print(error.args, str(error), error.__cause__ is None, error.__context__ is None, error.__traceback__ is not None)
