from initial import value as key
from shapes import Root,Peer
class Pair(Root,Peer):
    captured = key
    alias = captured
    def shared(self):
        return self.alias
class Child(Pair): pass
