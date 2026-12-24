from collections.abc import Hashable
class Derived(Hashable):
    def __hash__(self):return 4
print(isinstance(Derived(),Hashable),hash(Derived()))
