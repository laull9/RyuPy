from fixtures import star_facade as f
from fixtures.star_facade import helper
late = "not yet"
_hidden = "unchanged"
from fixtures.star_facade import *
print(helper is f.helper, first.Item is Item, api.live is live, item, _hidden, late)
previous = live
f.live = [9]
import fixtures.star_facade.late as loaded
from fixtures.star_facade import *
print(previous, live is f.live, late is loaded, helper.value, last.item)
