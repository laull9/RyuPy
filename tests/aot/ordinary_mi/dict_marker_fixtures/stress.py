class Tag:
    pass

class Vault(dict):
    pass

class Source:
    def __init__(self):
        self.provider = dict
        self.reads = 0
    @property
    def selected(self):
        self.reads += 1
        return self.provider
    def create(self):
        class Package(self.selected, Tag):
            pass
        return Package()

source = Source()
previous = None
total = 0
for i in range(512):
    base = Vault if i % 2 else dict
    source.provider = base
    item = source.create()
    if type(item) is previous or type(item).__bases__[0] is not base:
        raise ValueError("stale class")
    if type(item).__base__ is not base or type(item).__bases__[1] is not Tag:
        raise ValueError("base")
    item["i"] = i
    total += item["i"]
    previous = type(item)
print(source.reads, total, isinstance(item, Vault), isinstance(item, Tag))
