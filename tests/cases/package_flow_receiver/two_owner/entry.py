import p,q,sys
print(p.key,q.key,p.key is q.key,p.saved,q.saved,p.key is p.leaf.key,q.key is q.leaf.key,p.leaf is sys.modules['p.leaf'],q.leaf is sys.modules['q.leaf'])
