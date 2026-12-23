# 已有 class-cell 禁域保持；显式根类命名协议不消费 lexical cell。
events=[]
class Descriptor:
    def __set_name__(self,owner,name):
        events.append(name)
class Owner:
    value=Descriptor()
    def who(self):
        return __class__
print(events,Owner().who() is Owner)
