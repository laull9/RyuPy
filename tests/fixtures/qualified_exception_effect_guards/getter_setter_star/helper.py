import sys,operator,builtins
def redirect():
 edit=operator.attrgetter('set'+'attr')(builtins)
 edit(sys.modules['creek.leaf'],'__pack'+'age__','delta')
