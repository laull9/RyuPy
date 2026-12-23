# 不写死导出名；调用者从真实模块对象读取成功后的 namespace。
omega = 0
def marker():
    return "target"
from exports import *
