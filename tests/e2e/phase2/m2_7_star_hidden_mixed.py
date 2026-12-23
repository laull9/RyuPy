# 新旧真实来源混合，旧来源无关的私有模块键修改不继承新协议守卫。
import fixtures.star_hidden_mixed.old as old
old.__dir__ = lambda: []
from fixtures.star_hidden_mixed.relay import *
import fixtures.star_hidden_mixed.relay as relay
import fixtures.star_hidden_mixed.state as state

print(before, ordinary, payload, after is payload, advance(), hasattr(relay, "__state__"))
print(state.__state__, hasattr(state, "__discard__"), old.ordinary)
