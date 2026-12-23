import saffron
import sys
root,first,last,qualified,view=saffron.snapshot()
print(root is saffron, first is sys.modules['saffron.branch'], last is sys.modules['saffron.zone.leaf'])
print(qualified is root,view is root.branch,view is first,view)
print(root.zone.leaf is last,last.marker)
