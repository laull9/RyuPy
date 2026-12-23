import sys
from pathlib import Path
import typing
root=Path(sys.argv[1])
if sys.argv[2]=='with':
    sys.path.append(str(root))
try:
    from typing import Self
except ImportError:
    print("stdlib-missing")
    assert sys.version_info[:2]==(3,9)
    try:
        from typing_extensions import Self
    except ModuleNotFoundError as e:
        assert e.name=='typing_extensions' and sys.argv[2]=='without'
        print("extension-missing")
    else:
        assert Path(sys.modules['typing_extensions'].__file__).resolve()==root/'typing_extensions.py'
        print("extension",repr(Self),Self.__name__)
else:
    assert sys.version_info[:2] in ((3,12),(3,13))
    print("stdlib",repr(Self),Self is typing.Self)
    assert 'typing_extensions' not in sys.modules
