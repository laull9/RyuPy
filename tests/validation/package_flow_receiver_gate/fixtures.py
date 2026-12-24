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

CASES['plain_receiver']={
  "p/__init__.py": "from .initial import value as key\nprint('before',key)\nfrom .leaf import *\nprint('after',key)\n",
  "p/initial.py": "value=['old']\n",
  "p/leaf.py": "key=11\nabsent:int\n",
  "entry.py": "import p\nprint('result',p.key,hasattr(p,'absent'))\n"
}
CASES['ordinary_relative_control']=NEW_CASES['ordinary_relative_control']
HASHES={
  "metadata_flow_no_conflict": {
    "p/__init__.py": "a531fa75445df5bacd1f84c5a970dfbb66a09bbeef63bfaf7f1986d357626ea0",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "p/child.py": "e9e11886968f53c9ce93711dd28814af02624908cfe884376bbfd42b95df4098",
    "entry.py": "bc9a3f044bcde12483719cb156ac0e96f14bef3f1df0e4dc7616ee889172350e"
  },
  "source_retry_no_conflict": {
    "journal.py": "80240996f0afd01bbc37522842f7776718689df92cc86ae99186fb162cfc2444",
    "p/__init__.py": "0cdf780a94e9cae0219022f651bae3ed9aeec644e32fba0d8e6e0d0e37b9cf7e",
    "p/leaf.py": "82f07ec4eb1d17894f0f7865bd79eb0870f1b61cc0a8d3ddf4c284a2b0a17ff7",
    "entry.py": "5ca3f1c47b053a5779652042c2183196b4d02f793f849c15cfa19c25cc9e69fb"
  },
  "owner_retry_no_conflict": {
    "journal.py": "a68475b08b8e77672092774fb970a3ed043f4bee7646e4bdb15680d46da2ccd5",
    "p/__init__.py": "e17eaa49d72d3301df4e9af1ae007ed2975c742d04571cdd741a41901da8c4fe",
    "p/leaf.py": "d06d34bc1977ef74a1d3f9fa825626b253534c627849c29aded27b411cb13586",
    "entry.py": "853c7b2ab8369ea0befc8e10facb938413fd554a0c697fa22aa2e0fa7f375103"
  },
  "nested_receiver": {
    "canopy/__init__.py": "335469faf8232d43a97b00bdc476538e780c1febd3c984cb304d1e1142206b4f",
    "canopy/initial.py": "53d3385ff0995022c88aecb5bb4fb5f9adef145208e18967d9dcfef5e986b0c3",
    "canopy/inner/__init__.py": "0bf2628af6a75451218b58dd14e3bc86fb20ba436b27e9a49fa893d9e9123a68",
    "canopy/inner/leaf.py": "fb24ec4cb7694c8eee03ec4277b2d7c88ca89aa77ee99c8714089440ef716d01",
    "entry.py": "17e5e98f01c0d6d336f58fb722583008d9e76e8215adc1829287c09bb822c472"
  },
  "old_flow_receiver": {
    "initial.py": "2a9d8f10ce3570c96b911eed2f58ed630ad48f7415343676f45fdb1953c884f5",
    "yard/__init__.py": "1e0688aadc8cfcfc8858ffc5cec9774e0272c848876d4d9aa833c01e662d0842",
    "yard/leaf.py": "1adc9f73d651f3f38360f81490633329b76dfc4d77a9b0cc4f9a9e2e9fda65ed",
    "entry.py": "e15da03a3b91e725c533b09e5384f9bb2f997774609109f33c23db238afbe365"
  },
  "hidden_receiver": {
    "p/__init__.py": "bcdf8f8cf6a727f9a9b92a69886a400674f8ab16433af08d200d9456bb2e6cd5",
    "p/initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "p/leaf.py": "21106d0de37973a9e92c341a58cd45863cac33c187615574648814957c2ebfe1",
    "entry.py": "fd149a2a93e3c8c3aefbfb03d0a0ae41e5319f9da59c177d5e95f2afcbcf1984"
  },
  "many_sites": {
    "p/__init__.py": "f1d4b449f147d4a2a59ca2f2b71be077d6c743e5a35897ec74bb78f31b6a9c4e",
    "p/initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "p/left.py": "3b63a503ebf42011522bde25c45b699f893615e7a1877e631f322ee573224bd9",
    "p/right.py": "e3c7cad7e20cb2380a0240f0509b392905c3cc5f46aaa8d58d8a451687d82f2a",
    "entry.py": "081700cf397d154e0d93750c3572b6bf24dc06fc8d19e4179854c5fd9856de8d"
  },
  "attach_slot": {
    "p/__init__.py": "3a102e67ab0990bc676ebecc45a16b66e2a460e6f0eee0bc26d0b96d68ea782c",
    "p/initial.py": "53d3385ff0995022c88aecb5bb4fb5f9adef145208e18967d9dcfef5e986b0c3",
    "p/leaf.py": "08df4c437397b0a5bf0e1d7a5dc566d3e9f22e30eb0a1e3d0dd3adffc4b0fa67",
    "entry.py": "b32b1251c39e9074a2b84dfc9fcb27d67467111a7ab7fd7fa721e05489abe916"
  },
  "retry_source": {
    "journal.py": "80240996f0afd01bbc37522842f7776718689df92cc86ae99186fb162cfc2444",
    "p/__init__.py": "bcdf8f8cf6a727f9a9b92a69886a400674f8ab16433af08d200d9456bb2e6cd5",
    "p/initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "p/leaf.py": "82f07ec4eb1d17894f0f7865bd79eb0870f1b61cc0a8d3ddf4c284a2b0a17ff7",
    "entry.py": "4e3355080d4a4f08f04a0204bb636a89f90b562f50fba11a0ff3d91b0442b202"
  },
  "retry_owner": {
    "journal.py": "a68475b08b8e77672092774fb970a3ed043f4bee7646e4bdb15680d46da2ccd5",
    "p/__init__.py": "dc4de74909442382f2d3796853604418e61df7737dbd2f7742d84d35ddfd9830",
    "p/initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "p/leaf.py": "d06d34bc1977ef74a1d3f9fa825626b253534c627849c29aded27b411cb13586",
    "entry.py": "8c5cc6051f61072590d09d21c28a0dfaa229779d97b86a87c3424f742a749df0"
  },
  "external_context": {
    "p/__init__.py": "6646940e994826c74377997dd789017f218f7fc6a4617024c6bd982ae1b7964a",
    "p/initial.py": "18a22f6f4f4652c941594ffed90a5fe43df45f13f0b971db1beb9fcf58a2f8c5",
    "p/leaf.py": "e3ca309f7ae68ad9b33e0f42d83d2f40f51461af263ba342c941156e8b522d0b",
    "redirect.py": "d966fb8bdb721e255afc1278e542614b8c880ab6dbe2bde60471310074f0f723",
    "other/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "other/leaf.py": "8beadf2927e6677cd248e7187302b541f833099f1bf894ca32e4a53bfd6abc76",
    "entry.py": "52cc9673bcfcaf44d564adfa153331371ca2e48cd27d8d7429c4a17924774e16"
  },
  "wrong_level": {
    "p/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "p/inner/__init__.py": "786d928b866bd02f1221141419eacff78702b41ff3dbfb1578be880ee9a765b8",
    "p/inner/initial.py": "18a22f6f4f4652c941594ffed90a5fe43df45f13f0b971db1beb9fcf58a2f8c5",
    "entry.py": "e04016bbeab89f525bf30bb772fd8d5e18fd7ea257e5e46939b90f8f1cc4ef0b"
  },
  "absolute_star": {
    "p/__init__.py": "410848ff757abaf049ac1b0e5144b3232615b716dca7d9099ebfb846527e2280",
    "p/initial.py": "18a22f6f4f4652c941594ffed90a5fe43df45f13f0b971db1beb9fcf58a2f8c5",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "entry.py": "fa7a748e1cde169f246235effd3b037121ac5c32ab7d5ca13310b8a0e34e8c49"
  },
  "explicit_source": {
    "p/__init__.py": "f50e313e711afbc11b3035adad5e7ebf19a85d9ff34685959a815ad585db0520",
    "p/initial.py": "18a22f6f4f4652c941594ffed90a5fe43df45f13f0b971db1beb9fcf58a2f8c5",
    "p/leaf.py": "118f04761bfb50f97d70fb4e8e7b1ecff96f3ca3c35b4369c611b57e3524cad5",
    "entry.py": "fa7a748e1cde169f246235effd3b037121ac5c32ab7d5ca13310b8a0e34e8c49"
  },
  "symlink_receiver": {
    "p/__init__.py": "bcdf8f8cf6a727f9a9b92a69886a400674f8ab16433af08d200d9456bb2e6cd5",
    "p/initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "entry.py": "6f379cc59da2623f5f655552b4b75db2c7b643aa8bda1dafdc812b8b7819c89e"
  },
  "hardlink_receiver": {
    "p/__init__.py": "bcdf8f8cf6a727f9a9b92a69886a400674f8ab16433af08d200d9456bb2e6cd5",
    "p/initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "entry.py": "6f379cc59da2623f5f655552b4b75db2c7b643aa8bda1dafdc812b8b7819c89e"
  },
  "symlink_leaf": {
    "p/__init__.py": "bcdf8f8cf6a727f9a9b92a69886a400674f8ab16433af08d200d9456bb2e6cd5",
    "p/initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "entry.py": "6f379cc59da2623f5f655552b4b75db2c7b643aa8bda1dafdc812b8b7819c89e"
  },
  "hardlink_leaf": {
    "p/__init__.py": "bcdf8f8cf6a727f9a9b92a69886a400674f8ab16433af08d200d9456bb2e6cd5",
    "p/initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "entry.py": "6f379cc59da2623f5f655552b4b75db2c7b643aa8bda1dafdc812b8b7819c89e"
  },
  "symlink_ancestor": {
    "canopy/__init__.py": "335469faf8232d43a97b00bdc476538e780c1febd3c984cb304d1e1142206b4f",
    "canopy/initial.py": "53d3385ff0995022c88aecb5bb4fb5f9adef145208e18967d9dcfef5e986b0c3",
    "canopy/inner/__init__.py": "0bf2628af6a75451218b58dd14e3bc86fb20ba436b27e9a49fa893d9e9123a68",
    "canopy/inner/leaf.py": "fb24ec4cb7694c8eee03ec4277b2d7c88ca89aa77ee99c8714089440ef716d01",
    "entry.py": "17e5e98f01c0d6d336f58fb722583008d9e76e8215adc1829287c09bb822c472"
  },
  "hardlink_ancestor": {
    "canopy/__init__.py": "335469faf8232d43a97b00bdc476538e780c1febd3c984cb304d1e1142206b4f",
    "canopy/initial.py": "53d3385ff0995022c88aecb5bb4fb5f9adef145208e18967d9dcfef5e986b0c3",
    "canopy/inner/__init__.py": "0bf2628af6a75451218b58dd14e3bc86fb20ba436b27e9a49fa893d9e9123a68",
    "canopy/inner/leaf.py": "fb24ec4cb7694c8eee03ec4277b2d7c88ca89aa77ee99c8714089440ef716d01",
    "entry.py": "17e5e98f01c0d6d336f58fb722583008d9e76e8215adc1829287c09bb822c472"
  },
  "package_as_source_guard": {
    "p/__init__.py": "bcdf8f8cf6a727f9a9b92a69886a400674f8ab16433af08d200d9456bb2e6cd5",
    "p/initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "entry.py": "b3d7c2e098301a6e684525f62b78e8344b4da0e58642128a332665cfabd0ee91"
  },
  "static_consumer_guard": {
    "p/__init__.py": "5c5fd280b871813a569aa9a0c238fc2872ad74c0c2a720bbc7a7723d248b422e",
    "p/initial.py": "4670c193f32f266cce86fe4d5a3e0d74eb532d93f79479ab76d2ff420a6d7b60",
    "p/leaf.py": "bc0d85235e6136c3b1c6db09cc5ebc2aafb08fb1abfb8180972bd88a4683eeca",
    "entry.py": "03244d45f7ad4c610d4e1ee5fae58d15a137f3c07e571876ec6eaf1b978e16d0"
  },
  "child_attach_active": {
    "p/__init__.py": "3a102e67ab0990bc676ebecc45a16b66e2a460e6f0eee0bc26d0b96d68ea782c",
    "p/initial.py": "53d3385ff0995022c88aecb5bb4fb5f9adef145208e18967d9dcfef5e986b0c3",
    "p/leaf.py": "5733eda9b2de8b43a07272c08ae39a2121931c76cf6f5390ab6b7dd9d635f326",
    "entry.py": "3fd8d90a1bf2685a4d5c5bb646cbd059ddd35849f8979a842f4e074f91a55d45"
  },
  "cache_alias": {
    "p/__init__.py": "b418271fbb8c37fc68699e68ae51cb6024656aec93ee1b3769853e162dbeca24",
    "p/initial.py": "18a22f6f4f4652c941594ffed90a5fe43df45f13f0b971db1beb9fcf58a2f8c5",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "other.py": "ed9ef0ca6dc8fd750771f84e4a22f11ddac5125be7f435c46ecf8f4cf92c16cb",
    "entry.py": "81f001c1bb7cec43cdb5efc23de2281328cdd2a21f7e0304c81116b8c03845df"
  },
  "path_removed": {
    "p/__init__.py": "834a0c451c8faa1432be7e45d49cc9d907ae25696cda5beb7fece5dfa91b3f03",
    "p/initial.py": "18a22f6f4f4652c941594ffed90a5fe43df45f13f0b971db1beb9fcf58a2f8c5",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "entry.py": "2d1a4390df34195c5d43fc6151741fdfa6faa550b7bd52f6a597c6d6d2d039d0"
  },
  "metadata_redirect": {
    "p/__init__.py": "44ce234e6a5d515ddccb4ba8c3ac666ce13a927066853d503480039c2861fc0f",
    "p/initial.py": "18a22f6f4f4652c941594ffed90a5fe43df45f13f0b971db1beb9fcf58a2f8c5",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "other/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "other/leaf.py": "efe910b8f430f2a5840463419b1adb4a8c9d11c2dd65fa6d1f52de9f962ce70e",
    "entry.py": "b8cbe12ae7ea1f88520666f8e82e9af5135dd289fef541f77489d9d9c74fbed4"
  },
  "plain_receiver": {
    "p/__init__.py": "bcdf8f8cf6a727f9a9b92a69886a400674f8ab16433af08d200d9456bb2e6cd5",
    "p/initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "p/leaf.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "entry.py": "6f379cc59da2623f5f655552b4b75db2c7b643aa8bda1dafdc812b8b7819c89e"
  },
  "ordinary_relative_control": {
    "p/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "p/initial.py": "8bf867bb9665fbb9f5c0e2c2b1c36325930e3d2a6e07a24288b402f0a7be381d",
    "p/origin.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa",
    "p/consumer.py": "07bbdc3ea23f2a3628999580dbfed52370df124a19e0b524e1cf57f5943c9e5e",
    "entry.py": "6d84d582638e49167e9761f318736c38537fd7e96294c0bc8798369a0265789f"
  }
}
