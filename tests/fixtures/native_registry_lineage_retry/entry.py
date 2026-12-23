import sys
try:
 import estuary
except AttributeError:
 print('estuary' in sys.modules,'estuary.stage' in sys.modules)
p=sys.modules['xml.etree']
tree=sys.modules['xml.etree.ElementTree']
stage=sys.modules['estuary.stage']
print(stage.make is tree.Element,p.ElementTree is tree,sys.modules['xml'].etree is p)
stage.late=17
import estuary
node=estuary.make('a')
print(estuary.link(node,'b').tag,estuary.late,estuary.join('a','b'))
print(estuary.make is stage.make,sys.modules['os'].path is sys.modules['os.path'],hasattr(sys.modules['os'],'__path__'))
