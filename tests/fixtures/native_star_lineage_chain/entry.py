import harbor
import harbor.basin
print(harbor.log,harbor.namespace() is harbor.__dict__,harbor.basin.namespace() is harbor.basin.__dict__)
import harbor.basin.market
from harbor.basin.market import total
print(total(13,8),harbor.basin.market.original is harbor.basin.market.leaf.operation)
print(harbor.log)
