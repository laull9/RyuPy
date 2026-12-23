import gettext
class Derived(gettext.NullTranslations):
    def _parse(self,fp):
        self.data=fp
m=[]
d=Derived(fp=m)
print("derived",d.data is m,isinstance(d,gettext.NullTranslations))
