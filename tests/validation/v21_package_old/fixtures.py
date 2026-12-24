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

# Original source controls retained unchanged; additional general graphs.
NEW_CASES={
  "hidden_receiver": {
    "p/__init__.py": "from .initial import value as key\nprint('before',key)\nfrom .leaf import *\nprint('after',key)\n",
    "p/initial.py": "value=['old']\n",
    "p/leaf.py": "__local_flag__=9\nif True:\n key=17\nelse:\n key=18\n",
    "entry.py": "import p,sys\nprint(p.key,hasattr(p,'__local_flag__'),sys.modules['p.leaf'].__local_flag__)\n"
  },
  "many_sites": {
    "p/__init__.py": "from .initial import value as key\nsaved=key\nprint('before',saved)\nfrom .left import *\nprint('left',key is None,saved)\nfrom .right import *\nprint('right',key)\nfrom .left import *\nprint('again',key is None,saved)\n",
    "p/initial.py": "value=['old']\n",
    "p/left.py": "print('left init')\nkey=None\nabsent:int\n",
    "p/right.py": "print('right init')\nif True:\n key=17\nelse:\n key=18\n",
    "entry.py": "import p,sys\nprint('final',p.key is None,p.left is sys.modules['p.left'],p.right is sys.modules['p.right'],p.saved)\n"
  },
  "attach_slot": {
    "p/__init__.py": "from .initial import value as leaf\nprint('before',leaf)\nfrom .leaf import *\nprint('after',leaf)\n",
    "p/initial.py": "value='initial'\n",
    "p/leaf.py": "print('leaf init')\nleaf='exported'\nabsent:int\n",
    "entry.py": "import p,sys\nprint('identity',p.leaf,sys.modules['p.leaf'].leaf,p.leaf is sys.modules['p.leaf'])\n"
  },
  "retry_source": {
    "journal.py": "attempt=0\n",
    "p/__init__.py": "from .initial import value as key\nprint('before',key)\nfrom .leaf import *\nprint('after',key)\n",
    "p/initial.py": "value=['old']\n",
    "p/leaf.py": "import journal\njournal.attempt=journal.attempt+1\nprint('leaf try',journal.attempt)\ndef _try():\n if journal.attempt==1: raise ValueError('transient')\n_try()\nkey=11\nabsent:int\n",
    "entry.py": "import journal,sys\ntry: import p\nexcept ValueError: print('failed',journal.attempt,'p' in sys.modules,'p.initial' in sys.modules,'p.leaf' in sys.modules)\nsaved=sys.modules['p.initial']\nimport p\nprint('retry',journal.attempt,p.key,sys.modules['p.initial'] is saved,hasattr(p,'initial'),p.leaf is sys.modules['p.leaf'])\n"
  },
  "retry_owner": {
    "journal.py": "owners=0\nleaves=0\n",
    "p/__init__.py": "from .initial import value as key\nprint('before',key)\nfrom .leaf import *\nimport journal as _journal\n_journal.owners=_journal.owners+1\nprint('after',key)\nif _journal.owners==1: raise ValueError('owner fails')\n",
    "p/initial.py": "value=['old']\n",
    "p/leaf.py": "import journal as _journal\n_journal.leaves=_journal.leaves+1\nprint('leaf init',_journal.leaves)\nkey=['source']\nabsent:int\n",
    "entry.py": "import journal,sys\ntry: import p\nexcept ValueError: print('failed',journal.owners,journal.leaves,'p' in sys.modules,'p.leaf' in sys.modules)\nsaved=sys.modules['p.leaf']\nimport p\nprint('retry',journal.owners,journal.leaves,p.key is saved.key,sys.modules['p.leaf'] is saved,hasattr(p,'leaf'),hasattr(p,'initial'))\n"
  },
  "external_context": {
    "p/__init__.py": "from .initial import value as key\nimport redirect\nfrom .leaf import *\n",
    "p/initial.py": "value=4\n",
    "p/leaf.py": "print('wrong leaf ran')\nkey=11\nabsent:int\n",
    "redirect.py": "import p\np.__package__='other'\nprint('redirected')\n",
    "other/__init__.py": "",
    "other/leaf.py": "print('other leaf ran')\nkey=19\nabsent:int\n",
    "entry.py": "import p,sys\nprint(p.key,'p.leaf' in sys.modules,'other.leaf' in sys.modules)\n"
  },
  "wrong_level": {
    "p/__init__.py": "",
    "p/leaf.py": "key=11\nabsent:int\n",
    "p/inner/__init__.py": "from .initial import value as key\nfrom ..leaf import *\n",
    "p/inner/initial.py": "value=4\n",
    "entry.py": "import p.inner\nprint(p.inner.key)\n"
  },
  "absolute_star": {
    "p/__init__.py": "from .initial import value as key\nfrom p.leaf import *\n",
    "p/initial.py": "value=4\n",
    "p/leaf.py": "key=11\nabsent:int\n",
    "entry.py": "import p\nprint(p.key)\n"
  },
  "explicit_source": {
    "p/__init__.py": "from .initial import value as key\nfrom .leaf import *\n",
    "p/initial.py": "value=4\n",
    "p/leaf.py": "__all__=['key']\nkey=11\n",
    "entry.py": "import p\nprint(p.key)\n"
  },
  "ordinary_relative_control": {
    "p/__init__.py": "",
    "p/initial.py": "key=['old']\n",
    "p/origin.py": "key=11\nabsent:int\n",
    "p/consumer.py": "from .initial import key\nsaved=key\nprint('before',key)\nfrom .origin import *\nprint('after',key,saved)\n",
    "entry.py": "import p.consumer\nprint('identity',p.consumer.key,p.consumer.saved,hasattr(p.consumer,'absent'))\n"
  }
}
CASES.update(NEW_CASES)
for name in ('symlink_leaf','hardlink_leaf'):
    CASES[name]=dict(CASES['plain_receiver'])
for name in ('symlink_ancestor','hardlink_ancestor'):
    CASES[name]=dict(CASES['nested_receiver'])

NONCONFLICT={
  "metadata_flow_no_conflict": {
    "p/__init__.py": "from .leaf import *\nfrom .child import value as renamed\nprint('scope',__package__=='p',len(__path__),__spec__.submodule_search_locations is __path__)\n",
    "p/leaf.py": "key=11\nabsent:int\n",
    "p/child.py": "value=9\n",
    "entry.py": "import p,sys\nprint(p.key,p.renamed,p.leaf is sys.modules['p.leaf'],p.child is sys.modules['p.child'],hasattr(p,'absent'))\n"
  },
  "source_retry_no_conflict": {
    "journal.py": "attempt=0\n",
    "p/__init__.py": "from .leaf import *\nprint('after',key)\n",
    "p/leaf.py": "import journal\njournal.attempt=journal.attempt+1\nprint('leaf try',journal.attempt)\ndef _try():\n if journal.attempt==1: raise ValueError('transient')\n_try()\nkey=11\nabsent:int\n",
    "entry.py": "import journal,sys\ntry: import p\nexcept ValueError: print('failed',journal.attempt,'p' in sys.modules,'p.leaf' in sys.modules)\nimport p\nprint('retry',journal.attempt,p.key,p.leaf is sys.modules['p.leaf'])\n"
  },
  "owner_retry_no_conflict": {
    "journal.py": "owners=0\nleaves=0\n",
    "p/__init__.py": "from .leaf import *\nimport journal as _journal\n_journal.owners=_journal.owners+1\nprint('after',key)\nif _journal.owners==1: raise ValueError('owner fails')\n",
    "p/leaf.py": "import journal as _journal\n_journal.leaves=_journal.leaves+1\nprint('leaf init',_journal.leaves)\nkey=['source']\nabsent:int\n",
    "entry.py": "import journal,sys\ntry: import p\nexcept ValueError: print('failed',journal.owners,journal.leaves,'p' in sys.modules,'p.leaf' in sys.modules)\nsaved=sys.modules['p.leaf']\nimport p\nprint('retry',journal.owners,journal.leaves,p.key is saved.key,sys.modules['p.leaf'] is saved,hasattr(p,'leaf'))\n"
  }
}
CASES.update(NONCONFLICT)
CASES={name:CASES[name] for name in ["metadata_flow_no_conflict","source_retry_no_conflict","owner_retry_no_conflict","nested_receiver","old_flow_receiver","hidden_receiver","many_sites","attach_slot","retry_source","retry_owner","external_context","wrong_level","absolute_star","explicit_source","symlink_receiver","hardlink_receiver","symlink_leaf","hardlink_leaf","symlink_ancestor","hardlink_ancestor","package_as_source_guard","static_consumer_guard","child_attach_active","cache_alias","path_removed","metadata_redirect"]}
