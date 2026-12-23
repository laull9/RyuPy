"""互不相关的通知链：分发原始回调、重新赋值第一形参、同名参数和普通方法。"""
class Channel:
    def emit(self, item): return self.key + ":" + item
class ChannelHook(Channel):
    def emit(self, item): return "hook:" + item
    def forward(self, item): return super().emit(item)
    def changed(self, other, item):
        self = other
        return super().emit(item)
    def supplied(self, super): return super()
class Endpoint(ChannelHook):
    def emit(self, item): return "end:" + item
class Recorder:
    def save(self, item): return "saved:" + item
def notice(): return "local"
x,y=Endpoint(),Endpoint()
x.key,y.key="west","east"
packet = ChannelHook.forward
Endpoint.echo = packet
for send in [x.echo,y.forward]:
    print(send("A"))
print(packet(y,"B"), x.changed(y,"C"),ChannelHook.supplied(x,notice))
record=Recorder()
for call in [record.save,record.save]: print(call("D"))
