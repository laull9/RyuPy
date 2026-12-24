import p,sys
print(p.key,hasattr(p,'__local_flag__'),sys.modules['p.leaf'].__local_flag__)
