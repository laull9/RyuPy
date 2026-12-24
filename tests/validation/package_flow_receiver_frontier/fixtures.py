"""通用普通包真实接收方、元数据和物理身份边界；同一源码两独立原产品，不预言兼容。"""
CASES={
  "plain_receiver": {
    "p/__init__.py": "from .initial import value as key\nprint('before',key)\nfrom .leaf import *\nprint('after',key)\n",
    "p/initial.py": "value=['old']\n",
    "p/leaf.py": "key=11\nabsent:int\n",
    "entry.py": "import p\nprint('result',p.key,hasattr(p,'absent'))\n"
  },
  "nested_receiver": {
    "canopy/__init__.py": "marker='root'\n",
    "canopy/initial.py": "value='initial'\n",
    "canopy/inner/__init__.py": "from ..initial import value as token\nprint('before',token)\nfrom .leaf import *\nprint('after',token is None)\n",
    "canopy/inner/leaf.py": "token=None\nabsent:int\n",
    "entry.py": "import canopy.inner,sys\nprint(canopy.inner.token is None,canopy.inner is sys.modules['canopy.inner'],canopy.inner.leaf is sys.modules['canopy.inner.leaf'])\n"
  },
  "old_flow_receiver": {
    "initial.py": "flag='initial'\n",
    "yard/__init__.py": "import initial as key\nprint('before',key.flag)\nfrom .leaf import *\nprint('after',key)\n",
    "yard/leaf.py": "if True:\n key=17\nelse:\n key=18\n",
    "entry.py": "import yard\nprint(yard.key)\n"
  },
  "no_overlap_control": {
    "p/__init__.py": "from .leaf import *\nprint('scope',__package__=='p')\n",
    "p/leaf.py": "token=11\nabsent:int\n",
    "entry.py": "import p,sys\nprint(p.token,p.leaf is sys.modules['p.leaf'],hasattr(p,'absent'))\n"
  },
  "metadata_plain": {
    "p/__init__.py": "from .child import value as key\nprint('scope',__package__=='p',len(__path__),__spec__.submodule_search_locations is __path__)\n",
    "p/child.py": "value=9\n",
    "entry.py": "import p,sys\nprint(p.key,p.child is sys.modules['p.child'])\n"
  },
  "metadata_redirect": {
    "p/__init__.py": "from .initial import value as key\n__package__='other'\nfrom .leaf import *\n",
    "p/initial.py": "value=4\n",
    "p/leaf.py": "key=11\nabsent:int\n",
    "other/__init__.py": "",
    "other/leaf.py": "key=19\nabsent:int\n",
    "entry.py": "import p,sys\nprint(p.key,p.__package__,'p.leaf' in sys.modules,'other.leaf' in sys.modules)\n"
  },
  "path_removed": {
    "p/__init__.py": "from .initial import value as key\n__path__=[]\nfrom .leaf import *\n",
    "p/initial.py": "value=4\n",
    "p/leaf.py": "key=11\nabsent:int\n",
    "entry.py": "import sys\ntry: import p\nexcept ModuleNotFoundError as exc: print(exc.name,'p' in sys.modules,'p.initial' in sys.modules,'p.leaf' in sys.modules)\n"
  },
  "cache_alias": {
    "p/__init__.py": "from .initial import value as key\nimport sys,other\nsys.modules['p.leaf']=other\nfrom .leaf import *\n",
    "p/initial.py": "value=4\n",
    "p/leaf.py": "key=11\nabsent:int\n",
    "other.py": "key=19\n",
    "entry.py": "import p,sys,other\nprint(p.key,sys.modules['p.leaf'] is other,hasattr(p,'leaf'))\n"
  },
  "child_attach_active": {
    "p/__init__.py": "from .initial import value as leaf\nprint('before',leaf)\nfrom .leaf import *\nprint('after',leaf)\n",
    "p/initial.py": "value='initial'\n",
    "p/leaf.py": "import p as _owner\nprint('during',_owner.leaf)\nleaf='exported'\nabsent:int\n",
    "entry.py": "import p,sys\nprint(p.leaf,sys.modules['p.leaf'].leaf,p.leaf is sys.modules['p.leaf'])\n"
  },
  "package_as_source_guard": {
    "p/__init__.py": "from .initial import value as key\nprint('before',key)\nfrom .leaf import *\nprint('after',key)\n",
    "p/initial.py": "value=['old']\n",
    "p/leaf.py": "key=11\nabsent:int\n",
    "entry.py": "from p import *\nprint('export',key)\n"
  },
  "static_consumer_guard": {
    "p/__init__.py": "from .initial import Base as Alias\nclass Before(Alias): pass\nprior=Alias\nfrom .leaf import *\nclass After(Alias): pass\nprint(Before.__bases__[0] is prior,After.__bases__[0] is Alias,Alias is prior)\n",
    "p/initial.py": "class Base: pass\n",
    "p/leaf.py": "class Alias: pass\nabsent:int\n",
    "entry.py": "import p\n"
  },
  "symlink_receiver": {
    "p/__init__.py": "from .initial import value as key\nprint('before',key)\nfrom .leaf import *\nprint('after',key)\n",
    "p/initial.py": "value=['old']\n",
    "p/leaf.py": "key=11\nabsent:int\n",
    "entry.py": "import p\nprint('result',p.key,hasattr(p,'absent'))\n"
  },
  "hardlink_receiver": {
    "p/__init__.py": "from .initial import value as key\nprint('before',key)\nfrom .leaf import *\nprint('after',key)\n",
    "p/initial.py": "value=['old']\n",
    "p/leaf.py": "key=11\nabsent:int\n",
    "entry.py": "import p\nprint('result',p.key,hasattr(p,'absent'))\n"
  },
  "namespace_lineage_guard": {
    "p/__init__.py": "from .initial import value as key\nfrom .middle.leaf import *\nprint(key)\n",
    "p/initial.py": "value=4\n",
    "p/middle/leaf.py": "key=11\nabsent:int\n",
    "entry.py": "import p\n"
  }
}
