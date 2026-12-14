class Self:
    def __setattr__(self, key, value):
        if key == "loop":
            self.loop = value
        else:
            object.__setattr__(self, key, value)
s = Self()
try:
    s.loop = 0
except RecursionError as e:
    print(type(e).__name__)
s.valid = 3
print(s.valid, hasattr(s, "loop"))
