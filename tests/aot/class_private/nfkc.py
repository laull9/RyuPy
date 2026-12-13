class Probe:
    _＿x = 7
    def _＿read(self):
        return self._＿x
    def read(self):
        return self._＿read()
print(Probe().read())
