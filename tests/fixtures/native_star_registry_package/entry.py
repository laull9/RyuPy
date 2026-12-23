import atlas
import collections
import collections.abc
import urllib
import urllib.parse
import sys
print(atlas.map_type is collections.abc.Mapping,atlas.split is urllib.parse.urlsplit)
print(collections.abc is sys.modules['collections.abc'],urllib.parse is sys.modules['urllib.parse'])
print(hasattr(collections,'__path__'),hasattr(urllib,'__path__'),collections.__package__,urllib.__package__)
print(isinstance(collections.__path__,list),isinstance(urllib.__path__,list),bool(collections.__path__),bool(urllib.__path__))
print(collections.__path__ is collections.__spec__.submodule_search_locations,urllib.__path__ is urllib.__spec__.submodule_search_locations)
print(atlas.split('https://example.org/a').path)
