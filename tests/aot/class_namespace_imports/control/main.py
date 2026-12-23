import math
class Plain:
    value=math.sqrt(36)
    def method(self):
        import abc as local
        return self.value
print(Plain().method())
def test():
    import math as local
    return local.sqrt(4)
print(test())
