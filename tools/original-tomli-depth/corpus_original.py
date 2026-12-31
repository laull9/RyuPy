import sys
import tomli

# 通用测试观测器：仅报告完整值与类型，不修改或规范化原数据。
def types(value):
    if isinstance(value, dict):
        return {key: types(value[key]) for key in value}
    if isinstance(value, list):
        return [types(item) for item in value]
    return type(value).__name__

for path in sys.argv[1:]:
    print("input", path)
    with open(path, "rb") as stream:
        text = stream.read().decode()
    try:
        value = tomli.loads(text)
    except tomli.TOMLDecodeError as error:
        print("error", type(error).__name__, str(error))
    else:
        print("value", repr(value))
        print("types", repr(types(value)))
