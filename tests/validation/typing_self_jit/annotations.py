from typing import Self
class Chain:
    def same(self, previous: Self) -> Self:
        return previous
c=Chain()
print(c.same(c) is c)
print(Chain.same.__annotations__["previous"] is Self, Chain.same.__annotations__["return"] is Self)
