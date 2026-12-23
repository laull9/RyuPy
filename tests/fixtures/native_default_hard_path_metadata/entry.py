import os.path,sys,gallery,gallery.room,relay
print('entry',__spec__ is None,'/' in __file__,os.path.isfile(__file__))
print('unrelated',relay.__spec__ is None,'/' in relay.__file__,os.path.isfile(relay.__file__))
print('package',gallery.__spec__ is None,len(gallery.__path__),'/' in gallery.__file__,os.path.isfile(gallery.__file__))
room=gallery.room
print('nested',room.__spec__ is None,len(room.__path__),'/' in room.__file__,os.path.isfile(room.__file__))
print('located',room.__spec__ is not None and room.__spec__.submodule_search_locations is room.__path__)
room.__path__=[]
first=panel='sentinel'
try:
 from gallery.room import stamp as first, panel as panel
except ImportError:
 print('absent',first,panel,'gallery.room.panel' in sys.modules)
else:
 print('loaded',first,panel is sys.modules['gallery.room.panel'])
