"""独立的原生流类声明；业务只需要真实类身份，不创建未知流实例。"""
from io import TextIOWrapper as Carrier

class Journal(Carrier):
    label = "journal"
    def marker(self):
        return self.label
    def __del__(self):
        self.detach()

class Revision(Journal):
    label = "revision"
    def marker(self):
        return super().marker()
