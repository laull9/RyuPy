__class__="module"
class Root:
    __class__="class attribute"
    def defining(self, default=__class__):
        return __class__
    def default_value(self, default=__class__):
        return default
class Impostor:
    def defining(self,__class__):
        return __class__
