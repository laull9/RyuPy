import boreal
import sys
r=sys.modules['xml']
p=sys.modules['xml.etree']
leaf=sys.modules['xml.etree.ElementTree']
print(r.etree is p,p.ElementTree is leaf,boreal.make is leaf.Element)
print(r.__package__,p.__package__,leaf.__package__)
print(r.__path__ is r.__spec__.submodule_search_locations,p.__path__ is p.__spec__.submodule_search_locations,hasattr(leaf,'__path__'))
print(boreal.make('sample').tag,boreal.split('https://example.org/a').path)
