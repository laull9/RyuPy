import sys
import landing
print(landing.namespace() is landing.__dict__, landing.label, landing.Port().values(), landing.Token().value())
print(landing.Token is landing.facade.Token, landing.Token is landing.leaf.Token, landing.facade is sys.modules['landing.facade'])
