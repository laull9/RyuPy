import operator,builtins
from orchard import leaf
edit=operator.attrgetter('setattr')(builtins)
edit(leaf,'__package__','renamed')
import reader
print(reader.token,leaf.__package__,reader.token is leaf.token)
