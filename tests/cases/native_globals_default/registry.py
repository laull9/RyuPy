# 消费方修改模块字典时，读取和 global 写回使用同一个命名空间。
value = 7

def namespace():
    return globals()

def current():
    return value

def write(number):
    global value
    value = number
