# 调用目标必须在运行期读取，参数产生副作用前不能丢失当次 target。
def invoke(code, globals_dict, locals_dict):
    return eval(code, globals_dict, locals_dict)
def captured(change,code,g,l):
    return eval(change(code),g,l)
