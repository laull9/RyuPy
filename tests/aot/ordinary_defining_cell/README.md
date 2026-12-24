# Existing linked/sibling direct class-cell boundary
These exact sources were exercised against CPython 3.9.25 and 3.12.13, default native JIT and
real Linux x64 NativeAOT OneFile with the source directory removed. Both old ordinary class
graphs successfully build. On the newer ordinary-module cell route, native JIT has the real
defining-class cell, while selected AOT linked/sibling constructors still preserve the old
unsupported active lexical read, raising NameError after the graph's successful output.
These are explicit **non-equivalence** controls, not passing AOT Python differential cases.
The dormant and disjoint combined positive cases are under tests/cases/ordinary_defining_cell
and tests/e2e/phase3/m3_12_ordinary_defining_cell_sibling_*.
