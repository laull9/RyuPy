import sys,xml,xml.panel
print('source',xml.marker,xml.panel.key,xml.panel is sys.modules['xml.panel'])
try:
 from xml import etree
except ImportError:
 print('absent','xml.etree' in sys.modules)
except NotImplementedError:
 print('unsupported','xml.etree' in sys.modules)
else:
 print('registry-sibling',etree is sys.modules['xml.etree'],hasattr(xml,'etree'))

import depot,quiet
print('external-metadata',xml.__spec__ is None,quiet.__spec__ is None)
print('package-initial',depot.__spec__ is None,len(depot.__path__),quiet.mark)
depot.__path__.clear()
first=panel='unset'
try:
 from depot import token as first, panel as panel
except ImportError:
 print('not-found',first,panel,'depot.panel' in sys.modules)
else:
 print('loaded',first,panel is sys.modules['depot.panel'])
