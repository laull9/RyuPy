# 对照原始 0.10.2 源码的异常字段与后续恢复，不替换项目入口。
import toml

for invalid in ["data = {x = 1, x = 2}", "data = {x = 1, noValue}", "a = 1\na = 2"]:
    try:
        toml.loads(invalid)
    except toml.TomlDecodeError as problem:
        print(isinstance(problem, ValueError), type(problem) is toml.TomlDecodeError)
        print(problem.msg, problem.doc == invalid, problem.pos, problem.lineno, problem.colno)
        print(str(problem), problem.args)
    else:
        raise AssertionError("invalid input was accepted")
print(toml.loads("data = {x = 8}")["data"]["x"])
