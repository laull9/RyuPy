import p,sys
print(p.key,p.renamed,p.leaf is sys.modules['p.leaf'],p.child is sys.modules['p.child'],hasattr(p,'absent'))
