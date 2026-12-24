from initial import value as key
from shapes import Root,Peer
import initial
initial.value=["new"]
class Pair(Root,Peer):
    captured = key
    alias = captured
    def shared(self):
        return self.alias
class Child(Pair): pass
