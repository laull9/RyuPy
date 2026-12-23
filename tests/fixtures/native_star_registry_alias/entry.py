import relay
import os
import posixpath
import os.path as public
import sys
print(relay.join_path is posixpath.join,os.path is public,public is posixpath)
print(sys.modules['os.path'] is sys.modules['posixpath'],hasattr(os,'__path__'),public.__name__,repr(public.__package__))
print(relay.join_path('a','b'))
original=posixpath.join
posixpath.join=None
try:
    from os.path import join as current
    print(current is None,relay.join_path is original)
finally:
    posixpath.join=original
