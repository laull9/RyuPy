import saffron as owner
import saffron.branch
import saffron.branch as shadowed, saffron.zone.leaf as leaf
from saffron import original
def snapshot():
 return owner,original,leaf,saffron,shadowed
__all__=['snapshot']
