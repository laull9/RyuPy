# Search-list separator, not the directory separator. No host filesystem I/O.
import os
from os.path import pathsep

expected = ";" if os.name == "nt" else ":"
print(pathsep == expected, pathsep != os.path.sep)
print(os.pathsep is os.path.pathsep, pathsep is os.path.pathsep)
print(pathsep.join(["a", "", "b"]).split(os.path.pathsep))
print(("A:B" if os.name == "nt" else "A;B").split(pathsep))
