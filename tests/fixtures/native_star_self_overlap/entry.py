import bazaar
import sys
print(bazaar.after is bazaar.early,bazaar.second is bazaar.early,bazaar.second is sys.modules['bazaar.second'])
print(bazaar.unused is None,'bazaar.silent' in sys.modules)
print(bazaar.snapshot())
