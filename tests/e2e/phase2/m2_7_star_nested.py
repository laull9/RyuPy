late = "unattached"
_private = "not copied"
from fixtures.star_nested import *
old = tree
print(tree is q.tree, api.value is value, late, _private)
from fixtures.star_nested.replacement import *
print(tree, old is q.tree)
q.tree = [7]
import fixtures.star_nested.q.late as loaded
from fixtures.star_nested import *
print(tree is old, tree is q.tree, late)
from fixtures.star_nested.q import *
print(tree, late is loaded)
