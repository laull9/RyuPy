"""Test-only actual qualified source baseline; successful diagnostic is not compatibility."""
import hashlib,importlib.util,json,os,re,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from hard_pe import registrations,callarg,array_back,ldc,ldftn,newobj,hard_read_store,local_index
CASES={
  "ordinary_qualified_try": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf"
  },
  "nested_qualified_retry": {
    "files": {
      "mesa/__init__.py": "print('mesa init')\n",
      "mesa/arc/__init__.py": "print('arc init')\n",
      "mesa/arc/journal.py": "attempt=0\n",
      "mesa/arc/leaf.py": "from . import journal as _journal\n_journal.attempt=_journal.attempt+1\nprint('attempt',_journal.attempt)\nbase=['base']\ntry:\n alpha=['prefix']\n if _journal.attempt==1: raise TypeError('retry')\n beta=None\nexcept ValueError:\n alpha=['other']\n beta=7\n",
      "first.py": "from mesa.arc.leaf import *\n",
      "second.py": "from mesa.arc.leaf import *\n",
      "entry.py": "import mesa,sys\nfrom mesa import arc\nfrom mesa.arc import journal\ntry: import first\nexcept TypeError: print('failed',journal.attempt,'mesa.arc.leaf' in sys.modules,'first' in sys.modules,hasattr(arc,'leaf'))\nimport first,second\nfrom mesa.arc import leaf\nprint(journal.attempt,first.base,first.alpha,second.beta,first.alpha is second.alpha,leaf.alpha is second.alpha,arc.leaf is leaf,sys.modules['mesa.arc.leaf'] is leaf)\n"
    },
    "source": "mesa.arc.leaf"
  },
  "ordinary_qualified_old": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\nif True:\n token=['warm']\n flag=None\nelse:\n token=['other']\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf"
  },
  "relative_old_relay": {
    "files": {
      "beam/__init__.py": "print('beam init')\n",
      "beam/first.py": "base=['base']\nshared=['first']\n",
      "beam/last.py": "shared=['last']\nend=3\n",
      "beam/relay.py": "from .first import *\nif True:\n choice=['first']\nelse:\n choice=['other']\nfrom .last import *\n",
      "entry.py": "from beam.relay import *\nfrom beam import relay,first,last\nprint(base,shared,choice,end,base is first.base,shared is last.shared,choice is relay.choice)\n"
    },
    "source": "beam.relay"
  },
  "package_receiver_old": {
    "files": {
      "pond/__init__.py": "print('pond init')\nfrom .leaf import *\n",
      "pond/leaf.py": "print('pond leaf')\nif True:\n value=['yes']\n other=None\nelse:\n value=['no']\n other=7\n",
      "entry.py": "import pond,sys\nfrom pond import leaf\nprint(pond.value,pond.other,pond.value is leaf.value,pond.leaf is leaf,sys.modules['pond.leaf'] is leaf)\n"
    },
    "source": "pond.leaf"
  },
  "package_receiver_try": {
    "files": {
      "pond/__init__.py": "print('pond init')\nfrom .leaf import *\n",
      "pond/leaf.py": "print('pond leaf')\ntry:\n value=['yes']\n raise ValueError('select')\nexcept ValueError:\n value=['caught']\n other=None\nelse:\n other=7\n",
      "entry.py": "import pond,sys\nfrom pond import leaf\nprint(pond.value,pond.other,pond.value is leaf.value,pond.leaf is leaf,sys.modules['pond.leaf'] is leaf)\n"
    },
    "source": "pond.leaf"
  },
  "relative_try_relay": {
    "files": {
      "beam/__init__.py": "print('beam init')\n",
      "beam/first.py": "base=['base']\nshared=['first']\n",
      "beam/last.py": "shared=['last']\nend=3\n",
      "beam/relay.py": "from .first import *\ntry:\n choice=['first']\n raise ValueError('select')\nexcept ValueError:\n choice=['caught']\nfrom .last import *\n",
      "entry.py": "from beam.relay import *\nfrom beam import relay,first,last\nprint(base,shared,choice,end,base is first.base,shared is last.shared,choice is relay.choice)\n"
    },
    "source": "beam.relay"
  },
  "package_source_not_leaf": {
    "files": {
      "crest/__init__.py": "try:\n a=['a']\nexcept ValueError:\n a=['other']\n",
      "entry.py": "from crest import *\nimport crest\nprint(a,a is crest.a)\n"
    },
    "source": "crest"
  },
  "active_qualified_source": {
    "files": {
      "zone/__init__.py": "print('zone init')\n",
      "zone/leaf.py": "head=['head']\nfrom . import relay as _relay\ntry:\n tail=['tail']\nexcept ValueError:\n tail=['other']\n",
      "zone/relay.py": "from .leaf import *\nprint('relay prefix',head)\n",
      "entry.py": "from zone import leaf,relay\nprint(leaf.head is relay.head,leaf.tail,hasattr(relay,'tail'))\n"
    },
    "source": "zone.leaf"
  },
  "parent_hardlink": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf",
    "link": [
      "hard",
      "orchard/__init__.py",
      "copy.py"
    ]
  },
  "parent_symlink": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf",
    "link": [
      "symlink",
      "orchard/__init__.py",
      "orchard/copy.py"
    ]
  },
  "instance_ancestor": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\nlabel=['owner']\ndef keys():\n return globals()\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nprint(orchard.keys()['label'] is orchard.label)\nimport left\nfrom orchard import leaf\nimport right\nprint(left.token,right.token,leaf.token is right.token,sys.modules['orchard.leaf'] is leaf)\n"
    },
    "source": "orchard.leaf"
  },
  "active_cross_reader": {
    "files": {
      "park/__init__.py": "print('park init')\n",
      "park/leaf.py": "import sys as _sys\nhead=['head']\nimport reader as _reader\ntry:\n tail=['tail']\nexcept ValueError:\n tail=['other']\n",
      "reader.py": "from park.leaf import *\nprint('prefix',head)\n",
      "entry.py": "from park import leaf\nimport reader,sys\nprint(reader.head is leaf.head,leaf.tail,hasattr(reader,'tail'),sys.modules['park.leaf'] is leaf)\n"
    },
    "source": "park.leaf"
  },
  "parent_to_reader": {
    "files": {
      "vale/__init__.py": "print('vale init')\nimport waiting as _waiting\n",
      "vale/leaf.py": "print('leaf init')\ntry:\n value=['v']\nexcept ValueError:\n value=['other']\n",
      "waiting.py": "from vale.leaf import *\nprint('waiting',value)\n",
      "entry.py": "import vale,waiting,sys\nfrom vale import leaf\nprint(waiting.value is leaf.value,vale.leaf is leaf,sys.modules['vale.leaf'] is leaf)\n"
    },
    "source": "vale.leaf"
  },
  "direct_metadata_rebind": {
    "files": {
      "creek/__init__.py": "print('creek init')\n",
      "creek/leaf.py": "__package__='delta'\nfrom . import input as _input\ntry:\n answer=_input.answer\nexcept ValueError:\n answer=['fallback']\n",
      "creek/input.py": "answer=['creek']\n",
      "delta/__init__.py": "",
      "delta/input.py": "answer=['delta']\n",
      "reader.py": "from creek.leaf import *\n",
      "entry.py": "import creek,delta.input,reader\nfrom creek import leaf\nprint(reader.answer,reader.answer is leaf.answer,leaf.__package__)\n"
    },
    "source": "creek.leaf"
  },
  "external_metadata_rebind": {
    "files": {
      "creek/__init__.py": "print('creek init')\n",
      "creek/leaf.py": "import helper as _helper\n_helper.redirect()\nfrom . import input as _input\ntry:\n answer=_input.answer\nexcept ValueError:\n answer=['fallback']\n",
      "creek/input.py": "answer=['creek']\n",
      "delta/__init__.py": "",
      "delta/input.py": "answer=['delta']\n",
      "reader.py": "from creek.leaf import *\n",
      "entry.py": "import creek,delta.input,reader\nfrom creek import leaf\nprint(reader.answer,reader.answer is leaf.answer,leaf.__package__)\n",
      "helper.py": "import sys\ndef redirect():\n sys.modules['creek.leaf'].__package__='delta'\n"
    },
    "source": "creek.leaf"
  },
  "external_metadata_named_control": {
    "files": {
      "creek/__init__.py": "print('creek init')\n",
      "creek/leaf.py": "import helper as _helper\n_helper.redirect()\nfrom . import input as _input\ntry:\n answer=_input.answer\nexcept ValueError:\n answer=['fallback']\n",
      "creek/input.py": "answer=['creek']\n",
      "delta/__init__.py": "",
      "delta/input.py": "answer=['delta']\n",
      "reader.py": "from creek.leaf import answer\n",
      "entry.py": "import creek,delta.input,reader\nfrom creek import leaf\nprint(reader.answer,reader.answer is leaf.answer,leaf.__package__)\n",
      "helper.py": "import sys\ndef redirect():\n sys.modules['creek.leaf'].__package__='delta'\n"
    },
    "source": "creek.leaf"
  },
  "parent_live_path_empty": {
    "files": {
      "grove/__init__.py": "print('grove init')\n__path__=[]\n",
      "grove/leaf.py": "print('unexpected leaf')\ntry:\n value=1\nexcept ValueError:\n value=2\n",
      "reader.py": "from grove.leaf import *\n",
      "entry.py": "import grove,sys\ntry: import reader\nexcept ModuleNotFoundError: print('missing','grove.leaf' in sys.modules,'reader' in sys.modules,hasattr(grove,'leaf'))\n"
    },
    "source": "grove.leaf"
  },
  "parent_cache_alias": {
    "files": {
      "grove/__init__.py": "print('grove init')\n",
      "grove/leaf.py": "print('unexpected leaf')\ntry:\n value=1\nexcept ValueError:\n value=2\n",
      "reader.py": "from grove.leaf import *\n",
      "entry.py": "import grove,other,sys\nsys.modules['grove']=other\ntry: import reader\nexcept ModuleNotFoundError: print('wrong parent','grove.leaf' in sys.modules,'reader' in sys.modules,sys.modules['grove'] is other)\n",
      "other.py": "marker=True\n"
    },
    "source": "grove.leaf"
  },
  "new_source_hardlink": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf",
    "link": [
      "hard",
      "orchard/leaf.py",
      "orchard/copy.py"
    ]
  },
  "new_source_symlink": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf",
    "link": [
      "symlink",
      "orchard/leaf.py",
      "orchard/copy.py"
    ]
  },
  "new_receiver_hardlink": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf",
    "link": [
      "hard",
      "left.py",
      "copy.py"
    ]
  },
  "new_foreign_stem": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n",
      "orchard/leaf.pyc": "not executable"
    },
    "source": "orchard.leaf"
  },
  "static_qualified_consumer": {
    "files": {
      "bank/__init__.py": "",
      "origin.py": "class First: pass\nclass Second: pass\n",
      "bank/leaf.py": "from origin import First as _First,Second as _Second\ntry:\n Base=_First\nexcept ValueError:\n Base=_Second\n",
      "entry.py": "from bank.leaf import *\nclass Derived(Base): pass\nprint(Derived.__bases__[0] is Base)\n"
    },
    "source": "bank.leaf"
  },
  "qualified_alias_conflict": {
    "files": {
      "bank/__init__.py": "",
      "other.py": "choice=1\n",
      "bank/leaf.py": "try:\n choice=2\nexcept ValueError:\n choice=3\n",
      "entry.py": "from other import choice\nfrom bank.leaf import *\nprint(choice)\n"
    },
    "source": "bank.leaf"
  },
  "external_reflective_metadata": {
    "files": {
      "creek/__init__.py": "print('creek init')\n",
      "creek/leaf.py": "import helper as _helper\n_helper.redirect()\nfrom . import input as _input\ntry:\n answer=_input.answer\nexcept ValueError:\n answer=['fallback']\n",
      "creek/input.py": "answer=['creek']\n",
      "delta/__init__.py": "",
      "delta/input.py": "answer=['delta']\n",
      "reader.py": "from creek.leaf import *\n",
      "entry.py": "import creek,delta.input,reader\nfrom creek import leaf\nprint(reader.answer,reader.answer is leaf.answer,leaf.__package__)\n",
      "helper.py": "import sys\ndef redirect():\n setattr(sys.modules['creek.leaf'],'__package__','delta')\n"
    },
    "source": "creek.leaf"
  },
  "qualified_spec_direct": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "__spec__=None\nprint('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "left.py": "from orchard.leaf import *\n",
      "right.py": "from orchard.leaf import *\n",
      "entry.py": "import orchard,sys\nimport left\nfrom orchard import leaf\nsaved=leaf\nold=left.token\nleaf.token=['fresh']\nimport right\nprint(old,left.token,right.token,right.flag,old is left.token,right.token is leaf.token,sys.modules['orchard.leaf'] is saved,orchard.leaf is saved)\n"
    },
    "source": "orchard.leaf"
  },
  "parent_live_path_named_control": {
    "files": {
      "grove/__init__.py": "print('grove init')\n__path__=[]\n",
      "grove/leaf.py": "print('unexpected leaf')\ntry:\n value=1\nexcept ValueError:\n value=2\n",
      "reader.py": "from grove.leaf import value\n",
      "entry.py": "import grove,sys\ntry: import reader\nexcept ModuleNotFoundError: print('missing','grove.leaf' in sys.modules,'reader' in sys.modules,hasattr(grove,'leaf'))\n"
    },
    "source": "grove.leaf"
  },
  "parent_cache_alias_named_control": {
    "files": {
      "grove/__init__.py": "print('grove init')\n",
      "grove/leaf.py": "print('unexpected leaf')\ntry:\n value=1\nexcept ValueError:\n value=2\n",
      "reader.py": "from grove.leaf import value\n",
      "entry.py": "import grove,other,sys\nsys.modules['grove']=other\ntry: import reader\nexcept ModuleNotFoundError: print('wrong parent','grove.leaf' in sys.modules,'reader' in sys.modules,sys.modules['grove'] is other)\n",
      "other.py": "marker=True\n"
    },
    "source": "grove.leaf"
  },
  "warm_setter_star": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "reader.py": "from orchard.leaf import *\n",
      "entry.py": "import operator,builtins\nfrom orchard import leaf\nedit=operator.attrgetter('setattr')(builtins)\nedit(leaf,'__package__','renamed')\nimport reader\nprint(reader.token,leaf.__package__,reader.token is leaf.token)\n"
    },
    "source": "orchard.leaf"
  },
  "warm_setter_named": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "reader.py": "from orchard.leaf import token,flag\n",
      "entry.py": "import operator,builtins\nfrom orchard import leaf\nedit=operator.attrgetter('setattr')(builtins)\nedit(leaf,'__package__','renamed')\nimport reader\nprint(reader.token,leaf.__package__,reader.token is leaf.token)\n"
    },
    "source": "orchard.leaf"
  },
  "warm_spec_star": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "reader.py": "from orchard.leaf import *\n",
      "entry.py": "import operator\nfrom orchard import leaf\nspec=operator.attrgetter('__spec__')(leaf)\nspec.name='renamed.leaf'\nimport reader\nprint(reader.token,spec.name,reader.token is leaf.token)\n"
    },
    "source": "orchard.leaf"
  },
  "warm_spec_named": {
    "files": {
      "orchard/__init__.py": "print('orchard init')\n",
      "orchard/leaf.py": "print('leaf init')\ntry:\n token=['warm']\n raise ValueError('chosen')\nexcept ValueError:\n token=['caught']\n flag=None\nelse:\n flag=7\n",
      "reader.py": "from orchard.leaf import token,flag\n",
      "entry.py": "import operator\nfrom orchard import leaf\nspec=operator.attrgetter('__spec__')(leaf)\nspec.name='renamed.leaf'\nimport reader\nprint(reader.token,spec.name,reader.token is leaf.token)\n"
    },
    "source": "orchard.leaf"
  },
  "getter_setter_star": {
    "files": {
      "creek/__init__.py": "print('creek init')\n",
      "creek/leaf.py": "import helper as _helper\n_helper.redirect()\nfrom . import input as _input\ntry:\n answer=_input.answer\nexcept ValueError:\n answer=['fallback']\n",
      "creek/input.py": "answer=['creek']\n",
      "delta/__init__.py": "",
      "delta/input.py": "answer=['delta']\n",
      "reader.py": "from creek.leaf import *\n",
      "entry.py": "import creek,delta.input,reader\nfrom creek import leaf\nprint(reader.answer,reader.answer is leaf.answer,leaf.__package__)\n",
      "helper.py": "import sys,operator,builtins\ndef redirect():\n edit=operator.attrgetter('set'+'attr')(builtins)\n edit(sys.modules['creek.leaf'],'__pack'+'age__','delta')\n"
    },
    "source": "creek.leaf"
  },
  "getter_dict_star": {
    "files": {
      "creek/__init__.py": "print('creek init')\n",
      "creek/leaf.py": "import helper as _helper\n_helper.redirect()\nfrom . import input as _input\ntry:\n answer=_input.answer\nexcept ValueError:\n answer=['fallback']\n",
      "creek/input.py": "answer=['creek']\n",
      "delta/__init__.py": "",
      "delta/input.py": "answer=['delta']\n",
      "reader.py": "from creek.leaf import *\n",
      "entry.py": "import creek,delta.input,reader\nfrom creek import leaf\nprint(reader.answer,reader.answer is leaf.answer,leaf.__package__)\n",
      "helper.py": "import sys,operator\ndef redirect():\n metadata=operator.attrgetter('__di'+'ct__')(sys.modules['creek.leaf'])\n metadata['__pack'+'age__']='delta'\n"
    },
    "source": "creek.leaf"
  },
  "getter_dict_named": {
    "files": {
      "creek/__init__.py": "print('creek init')\n",
      "creek/leaf.py": "import helper as _helper\n_helper.redirect()\nfrom . import input as _input\ntry:\n answer=_input.answer\nexcept ValueError:\n answer=['fallback']\n",
      "creek/input.py": "answer=['creek']\n",
      "delta/__init__.py": "",
      "delta/input.py": "answer=['delta']\n",
      "reader.py": "from creek.leaf import answer\n",
      "entry.py": "import creek,delta.input,reader\nfrom creek import leaf\nprint(reader.answer,reader.answer is leaf.answer,leaf.__package__)\n",
      "helper.py": "import sys,operator\ndef redirect():\n metadata=operator.attrgetter('__di'+'ct__')(sys.modules['creek.leaf'])\n metadata['__pack'+'age__']='delta'\n"
    },
    "source": "creek.leaf"
  },
  "module_escape_list": {
    "files": {
      "bank/__init__.py": "",
      "bank/leaf.py": "try:\n value=['yes']\nexcept ValueError:\n value=['no']\n",
      "reader.py": "from bank.leaf import *\n",
      "entry.py": "from bank import leaf\nheld=[leaf]\nimport reader\nprint(reader.value,held[0] is leaf)\n"
    },
    "source": "bank.leaf"
  },
  "module_export_escape": {
    "files": {
      "bank/__init__.py": "",
      "bank/leaf.py": "import helper\ntry:\n value=['yes']\nexcept ValueError:\n value=['no']\n",
      "helper.py": "x=1\n",
      "entry.py": "from bank.leaf import *\nfrom bank import leaf\nprint(value,helper is leaf.helper)\n"
    },
    "source": "bank.leaf"
  },
  "unknown_attr_fallback": {
    "files": {
      "bank/__init__.py": "",
      "bank/leaf.py": "from . import data as _data\ntry:\n value=_data.missing\nexcept AttributeError:\n value=['fallback']\n",
      "bank/data.py": "present=1\n",
      "entry.py": "from bank.leaf import *\nprint(value)\n"
    },
    "source": "bank.leaf"
  }
}
PROVEN={"ordinary_qualified_try":["orchard.leaf",["left","right"],["token","flag"]],"nested_qualified_retry":["mesa.arc.leaf",["first","second"],["base","alpha","beta"]]}
CP_EQUAL=set(["ordinary_qualified_try","nested_qualified_retry","ordinary_qualified_old","relative_old_relay","package_receiver_old","external_metadata_named_control","parent_live_path_named_control","warm_setter_named","warm_spec_named"])
RUNTIME=set(["parent_cache_alias_named_control","getter_dict_named"])
STATIC=set(["package_receiver_try","relative_try_relay","package_source_not_leaf","active_qualified_source","parent_hardlink","parent_symlink","instance_ancestor","active_cross_reader","parent_to_reader","direct_metadata_rebind","external_metadata_rebind","parent_live_path_empty","parent_cache_alias","new_source_hardlink","new_source_symlink","new_receiver_hardlink","new_foreign_stem","static_qualified_consumer","qualified_alias_conflict","external_reflective_metadata","qualified_spec_direct","warm_setter_star","warm_spec_star","getter_setter_star","getter_dict_star","module_escape_list","module_export_escape","unknown_attr_fallback"])
EFFECT_STATIC=set(["parent_live_path_empty","parent_cache_alias","warm_setter_star","warm_spec_star","getter_setter_star","getter_dict_star","external_metadata_rebind","external_reflective_metadata","module_escape_list","module_export_escape","unknown_attr_fallback"])

def run(args,w,env=None):
    p=subprocess.run(list(map(str,args)),cwd=w,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr
def sha(b):return hashlib.sha256(b).hexdigest()

def audit(pe,reader,w,name,phase,source):
    d=json.loads(subprocess.check_output(["dotnet",str(reader),str(pe)],cwd=w))
    regs,seals,methods=registrations(d)
    print("ACTUAL_QUALIFIED_REGISTRATIONS",name,phase,d["Sha256"],regs,"hard_seals",seals,flush=True)
    ordinary=[];opens=[];records=[];sites={};site_calls=[];metadata=[]
    for m in d["Methods"]:
        il=m["IL"]
        for i,x in enumerate(il):
            q=next((k for k in ("ImportStar","ImportFlowStar","ImportHiddenFlowStar","ImportAnnotationFlowStar","ImportDeletionFlowStar") if callarg(x,k)),None)
            if q:
                start,keys=array_back(il,i-1);args=il[start-3:start+1]
                assert [v["Op"] for v in args[:3]]==["ldstr","ldstr","ldstr"],(name,args)
                owner,raw,pkg=[v["Arg"] for v in args[:3]]
                level=ldc(args[3]);resolved=importlib.util.resolve_name("."*level+raw,pkg) if level else raw
                assert owner in regs and m["Name"]==regs[owner]["init"],(name,owner,m["Name"],regs)
                assert resolved in regs,(name,owner,resolved,regs)
                ordinary.append((q,owner,raw,pkg,level,resolved,keys,x["Offset"],regs[owner]["init"],regs[resolved]["init"]))
            q=next((k for k in ("OpenFlowStar","OpenHiddenFlowStar","OpenAnnotationFlowStar","OpenDeletionFlowStar") if callarg(x,k)),None)
            if q:
                arg=il[i-1];assert arg["Op"]=="ldstr" and arg["Arg"] in regs and m["Name"]==regs[arg["Arg"]]["init"],(name,arg,m["Name"])
                opens.append((q,arg["Arg"],x["Offset"],m["Name"]))
            q=next((k for k in ("RecordFlowStar","RecordHiddenFlowStar","RecordAnnotationFlowStar","RecordDeletionFlowStar") if callarg(x,k)),None)
            if q:
                args=il[i-2:i];assert [v["Op"] for v in args]==["ldstr","ldstr"],args
                owner,key=[v["Arg"] for v in args]
                assert owner in regs and m["Name"]==regs[owner]["init"],(name,owner,key,m["Name"],regs)
                records.append((q,owner,key,x["Offset"],m["Name"],[(u["Op"],u["Arg"],u["Offset"]) for u in il[max(0,i-7):i]]))
            if callarg(x,"SealPackageFlowSite"):
                t=il[i-10:i]
                assert [v["Op"] for v in t]==["ldstr","ldnull","ldftn","newobj","ldc.i8","ldstr","ldnull","ldftn","newobj","ldc.i8"],t
                owner,src=t[0]["Arg"],t[5]["Arg"];site=int(t[4]["Arg"]);mode=int(t[9]["Arg"])
                assert ldftn(t[2])==regs[owner]["init"] and ldftn(t[7])==regs[src]["init"],(t,regs)
                newobj(t[3],"PyModuleInit");newobj(t[8],"PyModuleInit")
                assert (owner,site) not in sites
                assert regs[owner]["package"]==owner and regs[src]["package"]==owner and regs[owner]["file"]=="__init__.py",regs
                assert regs[src]["kind"]==regs[owner]["kind"]==(1 if phase=="JIT" else 2),regs
                sites[(owner,site)]=(src,mode)
            if callarg(x,"ImportPackageFlowStar"):
                t=il[i-3:i];assert t[0]["Op"]=="ldnull",t
                getter=ldftn(t[1]);newobj(t[2],"PyModuleGet")
                k,keys=array_back(il,i-4)
                assert [v["Op"] for v in il[k-3:k+1]]==["ldstr","ldc.i8","ldstr","ldc.i8"],il[k-3:k+1]
                owner,site,raw,level=[v["Arg"] for v in il[k-3:k+1]]
                assert int(level)==1 and getter==regs[owner]["getter"] and m["Name"]==regs[owner]["init"],(owner,m["Name"],getter,regs)
                site_calls.append((owner,int(site),raw,keys,x["Offset"],getter))
            if x["Op"]=="call" and any(k in str(x["Arg"]) for k in ("PrepareHardNamedFromList[","PrepareHardRelativeFromList[","ReadHardNamedFromList[","ImportModule[","ImportAttr[","ResolveRelative[","PrepareFrozenFromList[","RegisterInstanceSourceLocated[")):
                metadata.append((m["Name"],x["Offset"],x["Arg"],[(v["Op"],v["Arg"]) for v in il[max(0,i-11):i]]))
    assert {(owner,site) for owner,site,*_ in site_calls}==set(sites),(name,sites,site_calls)
    for owner,site,raw,keys,offset,getter in site_calls:assert sites[(owner,site)][0]==owner+"."+raw,(name,sites,site_calls)
    for key in regs:
        r=regs[key]
        if key!="__main__" and "." in key:
            parent=key.rsplit(".",1)[0]
            if parent in regs:assert regs[parent]["file"]=="__init__.py" and regs[parent]["package"]==parent,(name,key,regs)
    print("ACTUAL_QUALIFIED_SITES",name,phase,"ordinary",ordinary,"open",opens,"actual_records",records,"specific_sites",{str(k):v for k,v in sites.items()},"specific_calls",site_calls,"other_actual_import_calls",metadata,flush=True)
    print("ACTUAL_SOURCE_OWNER",name,phase,source,regs.get(source),flush=True)
    if name not in PROVEN:
        if name in STATIC:raise AssertionError(("guard produced PE",name))
        return
    claimed,receivers,expected=PROVEN[name]
    assert source==claimed and source in regs,(name,source,regs)
    reg=regs[source]
    kind=1 if phase=="JIT" else 2
    assert reg["kind"]==kind and reg["file"]=="leaf.py" and reg["package"]==source.rsplit(".",1)[0],(name,reg)
    parent=source
    while "." in parent:
        parent=parent.rsplit(".",1)[0]
        p=regs[parent]
        assert p["kind"]==kind and p["file"]=="__init__.py" and p["package"]==parent,(name,parent,p)
    assert [q for q in opens if q[1]==source]==[("OpenFlowStar",source,next(v[2] for v in opens if v[1]==source),reg["init"])],(name,opens)
    consumes=[v for v in ordinary if v[5]==source]
    assert {v[1] for v in consumes}==set(receivers) and len(consumes)==len(receivers),(name,consumes)
    assert all(v[0]=="ImportFlowStar" and v[2]==source and v[3]=="" and v[4]==0 and v[6]==expected and v[9]==reg["init"] for v in consumes),(name,consumes)
    assert not sites and not site_calls,(name,sites,site_calls)
    method=methods[reg["init"]];il=method["IL"];getter=methods[reg["getter"]]["IL"]
    writes=[]
    for i,x in enumerate(il):
        if not callarg(x,"RecordFlowStar"):continue
        assert il[i-2]["Op"]=="ldstr" and il[i-2]["Arg"]==source,(name,il[i-5:i+1])
        key=il[i-1]["Arg"];actual=il[i-3];assert actual["Op"]=="stsfld",(name,key,il[i-8:i+1])
        field=actual["Arg"]
        hits=[j for j,v in enumerate(getter) if v["Op"]=="ldstr" and v["Arg"]==key and j>0 and getter[j-1]["Op"]=="ldarg.0" and "SameName[" in str(getter[j+1]["Arg"])]
        assert len(hits)==1 and any(o["Op"]=="ldsfld" and o["Arg"]==field for o in getter[hits[0]+1:hits[0]+14]),(name,key,field,hits)
        writes.append((key,actual["Offset"],x["Offset"],field))
    assert set(v[0] for v in writes)==set(expected),(name,writes,expected)
    assert any(h["Kind"]=="Catch" for h in method["EH"]),(name,method["EH"])
    if name=="nested_qualified_retry":
        reads=[i for i,x in enumerate(il) if callarg(x,"ReadHardNamedFromList")]
        assert len(reads)==1,(name,reads)
        i=reads[0]+1
        if il[i]["Op"].startswith("stloc"):
            tmp=local_index(il[i],"stloc");i+=1
            assert local_index(il[i],"ldloc")==tmp;i+=1
        assert il[i]["Op"]=="stsfld",(name,il[i-5:i+3])
        field=il[i]["Arg"]
        hard_read_store(d,source,"_journal",field,("relative","mesa.arc","","journal",["journal"],[],1))
    print("ACTUAL_NEW_QUALIFIED_CERTIFICATE",name,phase,"source",reg,"receiver_actual_entries",consumes,"namespace_fields",writes,"EH",method["EH"],"existing_hard_named",seals,flush=True)


def main():
    cli,cp39,cp312,reader=map(lambda p:Path(p).resolve(),sys.argv[1:5])
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    assert subprocess.check_output([cp312,"-V"]).strip()==b"Python 3.12.13"
    summary={};audit_errors=[]
    for name,desc in CASES.items():
        files=desc["files"];source=desc["source"]
        with tempfile.TemporaryDirectory(prefix="ryu-qualified-source-baseline-") as temp:
            w=Path(temp);src=w/"src";src.mkdir()
            for f,s in files.items():
                path=src/f;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(s)
            if "link" in desc:
                mode,file,copy=desc["link"]
                path,other=src/file,src/copy
                if mode=="hard":os.link(path,other)
                else:path.rename(other);path.symlink_to(other.name)
                print("PHYSICAL_LINK",name,mode,path.is_symlink(),path.stat().st_ino,other.stat().st_ino,path.stat().st_nlink,str(path.resolve()),flush=True)
            entry=src/"entry.py";cp=[run([p,"-BS",entry],w) for p in (cp39,cp312)]
            assert cp[0]==cp[1] and cp[0][0]==0 and cp[0][2]==b"",cp
            print("CP_RAW",name,cp,{f:sha((src/f).read_bytes()) for f in files},flush=True)
            code="import sys,runpy,json; sys.path.insert(0,sys.argv[1]); runpy.run_path(sys.argv[2]); m=sys.modules.get(sys.argv[3]); print('CP_ONLY_ORDER',json.dumps(None if m is None else [k for k in m.__dict__ if not k.startswith('_')]))"
            orders=[run([p,"-BS","-c",code,src,entry,source],w) for p in (cp39,cp312)]
            assert orders[0]==orders[1] and orders[0][0]==0 and not orders[0][2] and orders[0][1].startswith(cp[0][1]),orders
            print("CP_ONLY_SOURCE_NAMESPACE_ORDER",name,source,json.loads(orders[0][1][len(cp[0][1]):].split(maxsplit=1)[1]),flush=True)
            jit=run([cli,"--native","run",entry],w);print("JIT_RAW",name,jit,flush=True)
            jt=src/"__pycache__/entry/internal/entry.dll";has_jit=jt.is_file()
            if has_jit:
                try:audit(jt,reader,w,name,"JIT",source)
                except Exception:traceback.print_exc();audit_errors.append((name,"JIT"))
            else:print("NO_JIT_PE",name,flush=True)
            out=w/"build";built=run([cli,"--native","build",entry,"--onefile","-o",out],w);print("BUILD_RAW",name,built,flush=True)
            if built[0]==0:
                assert list(out.rglob("*.ilc.rsp"))
                pe,=[v for v in (out/"entry.build").rglob("entry.dll") if v.parent.name.startswith("attempt-")]
                try:audit(pe,reader,w,name,"ILC",source)
                except Exception:traceback.print_exc();audit_errors.append((name,"ILC"))
                assert not [v for v in (out/"entry.dist").rglob("*") if v.is_file() and (v.suffix in (".py",".pyc") or "libpython" in v.name.lower())]
                folder=w/"搬迁";folder.mkdir();exe=folder/"app";shutil.move(out/"entry.onefile/entry",exe);shutil.rmtree(src);shutil.rmtree(out)
                empty=w/"empty";empty.mkdir();env=dict(PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONHOME="/missing",PYTHONPATH="/missing",DOTNET_ROOT="/missing",LC_ALL="C.UTF-8",LD_DEBUG="files",LD_DEBUG_OUTPUT=str(w/"trace"))
                moved=run([exe],empty,env);print("MOVED_RAW",name,moved,sha(exe.read_bytes()),flush=True)
                traces=[v.read_bytes().lower() for v in w.glob("trace.*")]
                assert sum(b"transferring control:" in v for v in traces)>=2 and not any(k in t for t in traces for k in (b"libpython",b"libcoreclr",b"libhostfxr",b"ryupy.cpython")) and not list(empty.iterdir())
                aot="CP_EQUAL" if moved==cp[0] else "RUNTIME_DIFFERENCE"
            else:
                no_pe=not list(out.rglob("*.ilc.rsp")) and not list(out.rglob("entry.dll"))
                aot="STATIC_REFUSAL" if built[0]==1 and re.search(rb"\[E\d{4}\] Error",built[2]) and no_pe else "BUILD_DIFFERENCE"
                print("AOT_FAILURE_KIND",name,aot,"no_PE_or_ILC",no_pe,flush=True)
            j="CP_EQUAL" if jit==cp[0] else ("STATIC_REFUSAL" if not has_jit and re.search(rb"\[E\d{4}\] Error",jit[2]) else "RUNTIME_DIFFERENCE")
            summary[name]=[j,aot]
            if name in EFFECT_STATIC:
                assert j==aot=="STATIC_REFUSAL",(name,j,aot)
                # 必须是真实闭合MIR终验拒绝，不以其他编译错误冒充此守卫。
                assert "闭合值/效果".encode() in jit[2] and "闭合值/效果".encode() in built[2],(name,jit,built)
            if name=="parent_cache_alias_named_control":
                assert jit[0]==1 and b"registered module names and their package prefixes cannot be replaced" in jit[2] and moved==jit,(name,jit,moved)
            if name=="getter_dict_named":
                assert jit[0]==1 and b"has no attribute '__dict__'" in jit[2] and moved==jit,(name,jit,moved)
    print("QUALIFIED_EFFECT_ACTUAL_GATE",json.dumps(summary,sort_keys=True),"AUDIT_ERRORS",audit_errors,flush=True)
    assert not audit_errors
    assert all(summary[n]==["CP_EQUAL","CP_EQUAL"] for n in CP_EQUAL),summary
    assert all(summary[n]==["STATIC_REFUSAL","STATIC_REFUSAL"] for n in STATIC),summary
    assert all(summary[n]==["RUNTIME_DIFFERENCE","RUNTIME_DIFFERENCE"] for n in RUNTIME),summary
if __name__=="__main__":main()
