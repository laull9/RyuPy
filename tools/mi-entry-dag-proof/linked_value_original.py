# Exact bytes as emitted in v21 original run 51514027917/job159201956954.
CASES={
  "linked_value_control": {
    "shapes.py": "class Root:\n def pick(self): return 'root'\nclass Peer: pass\n",
    "initial.py": "value=['old']\n",
    "use.py": "from shapes import Root,Peer\nfrom initial import value as key\nclass Pair(Root,Peer):\n captured=key\n",
    "entry.py": "import use\nprint(use.Pair().pick(),use.Pair.captured,use.key)\n"
  },
  "linked_value_guard": {
    "shapes.py": "class Root:\n def pick(self): return 'root'\nclass Peer: pass\n",
    "initial.py": "value=['old']\n",
    "use.py": "from shapes import Root,Peer\nfrom initial import value as key\nclass Pair(Root,Peer):\n captured=key\nfrom origin import *\n",
    "entry.py": "import use\nprint(use.Pair().pick(),use.Pair.captured,use.key)\n",
    "origin.py": "key=11\nabsent:int\n"
  }
}
HASHES={
  "linked_value_control": {
    "shapes.py": "ef4b79cbd1731f9fb624131e7b1ebf85685dc61ab5ffc70186a4f0c27e7b5688",
    "initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "use.py": "a8b58e202d0a9972e2eb0a8b651dd222916ababe32f69d85b82b5e039a7a4d75",
    "entry.py": "5e34f49076f462771d9f02068a8969ccc6821840ff2655a8b4e12e6a0493f874"
  },
  "linked_value_guard": {
    "shapes.py": "ef4b79cbd1731f9fb624131e7b1ebf85685dc61ab5ffc70186a4f0c27e7b5688",
    "initial.py": "6bf1e48f85188880c13091b25b0f57a9074559cc7bf616c62e4d86f1a839ca6f",
    "use.py": "55ff9b9b050a68b4dc0ed0835f1909d503a7312c8b274180753ef143d7f3516d",
    "entry.py": "5e34f49076f462771d9f02068a8969ccc6821840ff2655a8b4e12e6a0493f874",
    "origin.py": "22b75c2e508a1b47371e0f3fc3fd4328d7b301b4826c10671c48b09803264cfa"
  }
}
