# 独立非数据描述符：测试真实 owner、实例读取、字典遮蔽和恢复，不用六源码。
import types


class Getter:
    def __get__(self, instance, owner):
        if instance is None:
            return owner
        return (instance.__name__, owner.__name__)


class LevelOne(types.ModuleType):
    pass


class LevelTwo(LevelOne):
    pass


LevelOne.info = Getter()
mod = LevelTwo("unit")
print(LevelTwo.info is LevelTwo, mod.info)
mod.__dict__["info"] = 41
print(mod.info)
del mod.info
print(mod.info)
