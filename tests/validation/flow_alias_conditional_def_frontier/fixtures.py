"""普通别名冲突槽的模块级条件def额外绑定与真正函数局部def边界。"""
CASES={
  "conditional_after": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\nflag=True\nfrom origin import *\nprint('star',key)\nif flag:\n def key(): return 23\nprint('conditional',key())\n"
  },
  "conditional_before": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\nflag=True\nif flag:\n def key(): return 23\nprint('conditional',key())\nfrom origin import *\nprint('star',key)\n"
  },
  "conditional_untaken": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\nfrom origin import *\nif False:\n def key(): return 23\nprint('star',key)\n"
  },
  "conditional_only": {
    "initial.py": "value=4\n",
    "entry.py": "from initial import value as key\nflag=True\nif flag:\n def key(): return 23\nprint('conditional',key())\n"
  },
  "nested_local": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\ndef local():\n def key(): return 23\n return key()\nprint('local',local(),key)\nfrom origin import *\nprint('star',key,local())\n"
  },
  "simple_flow": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\nprint('before',key)\nfrom origin import *\nprint('after',key)\n"
  }
}
