import canopy.inner,sys
print(canopy.inner.token is None,canopy.inner is sys.modules['canopy.inner'],canopy.inner.leaf is sys.modules['canopy.inner.leaf'])
