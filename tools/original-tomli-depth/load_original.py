import sys
import tomli

# 通用测试观测器：仅报告完整值与类型，不修改或规范化原数据。
def types(value):
    if isinstance(value, dict):
        return {key: types(value[key]) for key in value}
    if isinstance(value, list):
        return [types(item) for item in value]
    return type(value).__name__

path = sys.argv[1]
with open(path, "rb") as stream:
    value = tomli.load(stream)
print("value", repr(value))
print("types", repr(types(value)))
