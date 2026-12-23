# A real different module exposes same-named Python callables; identity, not spelling, decides execution.
__name__="builtins"
seen=[]
def exec(source,g,l):
    seen.append((source,g["quantity"],l["quantity"]))
    return 72
def compile(source,file,mode):
    seen.append((source,file,mode))
    return 73
