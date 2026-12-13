"""独立归因：不使用 module、内建派生类或第三方依赖。"""


class __Axis:
    def __init__(self):
        self.__token = 7

    def __value(self):
        return self.__token

    def call(self):
        return self.__value()


item = __Axis()
print(item.call(), hasattr(item, "_Axis__token"), hasattr(item, "__token"),
      hasattr(__Axis, "_Axis__value"), hasattr(__Axis, "__value"))
