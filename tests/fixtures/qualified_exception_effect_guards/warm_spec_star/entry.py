import operator
from orchard import leaf
spec=operator.attrgetter('__spec__')(leaf)
spec.name='renamed.leaf'
import reader
print(reader.token,spec.name,reader.token is leaf.token)
