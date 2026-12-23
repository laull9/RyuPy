# Parent edge diagnostic only
The ordinary imported dataclass model finishes definition before entry invokes
it. Entry and runners contain no class-body shape; post-init is a real ordinary
compiled source method. CP's generated dataclass __init__ is a real intermediate
Python activation. Exact 54b112074d0f90b6c465c3f5cf3be64a5bb0807a PyRuntimeDataclass.cs
1b5b0b707e0769082dc70cbaeb93e94f4789bdb1 generates native PyFunction init closure
and calls actual user __post_init__ through PyOps.CallValue; it does not establish
a Python __init__ activation there. Preserve the actual dual CP and old native
public traceback (independent of unavailable _getframe) and physical PE/OneFile
before concluding whether visible active sources alone can prove complete edges.
No native implementation or compatibility promotion in this test-only branch.
