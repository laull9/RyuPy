from .leaf import *
from .child import value as renamed
print('scope',__package__=='p',len(__path__),__spec__.submodule_search_locations is __path__)
