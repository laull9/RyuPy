# 首次查询必须求 hash；即使 hash 递归改表、触发扩容或失败，也不能跳过/重复。
class Key:
    def __init__(self, action):
        self.action = action
        self.depth = 0

    def __hash__(self):
        print("hash", self.action, self.depth)
        if self.depth == 0:
            self.depth = 1
            if self.action == "insert":
                table[self] = marker
                for i in range(40):
                    table[i] = i
            if self.action == "nested":
                print("inner", table.get(self, fallback) is fallback)
            if self.action == "raise":
                table["effect"] = marker
                raise ValueError("bad hash")
        return 1000


marker = []
fallback = []
for action in ["insert", "nested", "raise", "miss"]:
    table = {}
    key = Key(action)
    try:
        value = table.get(key, fallback)
        print(action, value is marker, value is fallback, len(table))
    except ValueError:
        print("raised", table.get("effect") is marker, len(table))
for obj in [[], {}, ([],)]:
    try:
        print({}.get(obj))
    except TypeError:
        print("unhashable")
print({}.get(None) is None, {None: marker}.get(None, fallback) is marker)
print({}.get(Key("one")) is None)
