# 普通字面量类保持静态；潜在 factory 返回无 hook 真对象时沿正常终结。
class Literal:
    tag=9
    def get(self):
        return self.tag
def factory():
    return 42
class Plain:
    value=factory()
    def get(self):
        return self.value
print(Literal().get(),Plain().get(),Plain.value)
