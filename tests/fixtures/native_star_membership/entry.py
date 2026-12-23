import sys
import uno
print(uno.kept, uno.kept_nonempty, uno.added, uno.renamed)
assert uno.namespace() is uno.__dict__
assert uno.child is sys.modules['uno.child']
