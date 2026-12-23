import sys
try:
    import bay
except AttributeError as err:
    print(str(err))
journal = sys.modules['bay.journal']
view = sys.modules['bay.view']
source = sys.modules['bay.source']
old = journal.runs[0]
print('bay' in sys.modules,old['Reader'] is view.Reader, old['stable'] is source.Token,old['final'])
view.__all__ = ('final','Reader','stable')
source.item = 44
import bay
print(bay.Reader().read(),bay.stable().read(),bay.final,old['final'])
print(bay.namespace() is journal.runs[1],old is bay.__dict__,'view' in bay.__dict__,'source' in bay.__dict__,'journal' in bay.__dict__)
