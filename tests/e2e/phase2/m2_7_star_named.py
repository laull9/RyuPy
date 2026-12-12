# Package internals and unlisted imports must not replace earlier bindings.
dropped = other = one = "old"
from fixtures.star_named import *
print(first is mixed.first, second is mixed.second, dropped, one)
print(third is direct.third, extra is direct.extra, other)
saved = first
mixed.first = [8]
mixed.__all__[0] = "first"
mixed.__all__[1] = "second"
from fixtures.star_named.mixed import *
print(first is mixed.first, first, second, dropped)
from fixtures.star_named import *
print(first is saved, first is mixed.first, first)
