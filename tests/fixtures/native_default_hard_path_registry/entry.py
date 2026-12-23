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
