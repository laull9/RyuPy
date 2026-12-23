"""模块 B：与模块 A 同名的全局对象和别名必须独立。"""
events = []
missing = bytes


def resolve():
    events.append('resolve')
    return missing


type Token = resolve()
