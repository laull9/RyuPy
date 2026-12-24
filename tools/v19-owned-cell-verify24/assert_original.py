"""Assert the immutable v16 diagnostic's actual old observations, not merely CI status."""
from pathlib import Path
import sys
log = Path(sys.argv[1]).read_text()
lines = log.splitlines()
expected = [
  "known_owner CP312 0 b\"owner True True True 42\\nmodule-metadata decoy True\\nbefore ('first', 'old') old first\\ndict-write ('second', 'new') old True second\\nmodule-write third True ('third', 'old')\\nadd 22\\ndeleted True\\nrestore ('third', 'old') old\\nreadonly\\n\" b''",
  "known_owner CP39 0 b\"owner True True True 42\\nmodule-metadata decoy True\\nbefore ('first', 'old') old first\\ndict-write ('second', 'new') old True second\\nmodule-write third True ('third', 'old')\\nadd 22\\ndeleted True\\nrestore ('third', 'old') old\\nreadonly\\n\" b''",
  "known_owner JIT 0 b\"owner True True True 42\\nmodule-metadata decoy True\\nbefore ('first', 'old') old first\\ndict-write ('second', 'new') old True second\\nmodule-write third True ('third', 'old')\\nadd 22\\ndeleted True\\nrestore ('third', 'old') old\\nreadonly\\n\" b''",
  "ACTUAL_JIT_CP_MATCH known_owner True True",
  "EXPECTED_VS_ACTUAL_PLAN known_owner True {'origin': 'ordinary-reflected-namespace'}",
  "TYPED_CONTROL_REAL RegisterSourceLocated True",
  "known_owner OneFile 0 b\"owner True True True 42\\nmodule-metadata decoy True\\nbefore ('first', 'old') old first\\ndict-write ('second', 'new') old True second\\nmodule-write third True ('third', 'old')\\nadd 22\\ndeleted True\\nrestore ('third', 'old') old\\nreadonly\\n\" b''",
  "ACTUAL_MOVED_CP_MATCH known_owner True True JIT_MOVED True",
  "opaque_alias CP312 0 b'ordinary attr decoy\\ncallable True first decoy\\nlive changed changed True\\n' b''",
  "opaque_alias CP39 0 b'ordinary attr decoy\\ncallable True first decoy\\nlive changed changed True\\n' b''",
  "opaque_alias JIT 1 b'ordinary attr decoy\\ncallable True first decoy\\n' b'NotImplementedError: function global environment is not available for static functions\\n'",
  "ACTUAL_JIT_CP_MATCH opaque_alias False False",
  "EXPECTED_VS_ACTUAL_PLAN opaque_alias True {}",
  "opaque_alias OneFile 1 b'ordinary attr decoy\\ncallable True first decoy\\n' b'NotImplementedError: function global environment is not available for static functions\\n'",
  "ACTUAL_MOVED_CP_MATCH opaque_alias False False JIT_MOVED True",
  "factory CP312 0 b\"events ('warm', 'orders', 'open', 1) ('warm', 'audit', 'open', 1) ('warm', 'orders', 'tick', 2)\\ncells True True\\nowner True True\\nmutated ('cool', 'orders', 'close', 3) ('cool', 'audit', 'close', 2)\\n\" b''",
  "factory CP39 0 b\"events ('warm', 'orders', 'open', 1) ('warm', 'audit', 'open', 1) ('warm', 'orders', 'tick', 2)\\ncells True True\\nowner True True\\nmutated ('cool', 'orders', 'close', 3) ('cool', 'audit', 'close', 2)\\n\" b''",
  "factory JIT 1 b\"events ('warm', 'orders', 'open', 1) ('warm', 'audit', 'open', 1) ('warm', 'orders', 'tick', 2)\\ncells True True\\n\" b'NotImplementedError: function global environment is not available for static functions\\n'",
  "ACTUAL_JIT_CP_MATCH factory False False",
  "EXPECTED_VS_ACTUAL_PLAN factory True {}",
  "factory OneFile 1 b\"events ('warm', 'orders', 'open', 1) ('warm', 'audit', 'open', 1) ('warm', 'orders', 'tick', 2)\\ncells True True\\n\" b'NotImplementedError: function global environment is not available for static functions\\n'",
  "ACTUAL_MOVED_CP_MATCH factory False False JIT_MOVED True",
  "decorated CP312 0 b\"event ('source', ('entry', 7)) __main__ __main__\\nclosure True True\\ndefinition-owner True True\\nlive ('changed', ('entry', 8)) changed\\n\" b''",
  "decorated CP39 0 b\"event ('source', ('entry', 7)) __main__ __main__\\nclosure True True\\ndefinition-owner True True\\nlive ('changed', ('entry', 8)) changed\\n\" b''",
  "decorated JIT 1 b\"event ('source', ('entry', 7)) __main__ __main__\\nclosure True True\\n\" b'NotImplementedError: function global environment is not available for static functions\\n'",
  "ACTUAL_JIT_CP_MATCH decorated False False",
  "EXPECTED_VS_ACTUAL_PLAN decorated True {}",
  "decorated OneFile 1 b\"event ('source', ('entry', 7)) __main__ __main__\\nclosure True True\\n\" b'NotImplementedError: function global environment is not available for static functions\\n'",
  "ACTUAL_MOVED_CP_MATCH decorated False False JIT_MOVED True",
  "recovered CP312 0 b\"first 1\\nold ('old', 'owner') True\\nold-map old\\nretry True ('old', 'owner') ('new', 'owner')\\nindependent True\\nlive ('restored', 'owner') ('new', 'owner')\\n\" b''",
  "recovered CP39 0 b\"first 1\\nold ('old', 'owner') True\\nold-map old\\nretry True ('old', 'owner') ('new', 'owner')\\nindependent True\\nlive ('restored', 'owner') ('new', 'owner')\\n\" b''",
  "recovered JIT 0 b\"first 1\\nold ('old', 'owner') True\\nold-map-refused\\nretry-refused ('old', 'owner')\\n\" b''",
  "ACTUAL_JIT_CP_MATCH recovered False False",
  "recovered OneFile 0 b\"first 1\\nold ('old', 'owner') True\\nold-map-refused\\nretry-refused ('old', 'owner')\\n\" b''",
  "ACTUAL_MOVED_CP_MATCH recovered False False JIT_MOVED True"
]
missing = [s for s in expected if s not in lines]
assert not missing, missing
assert any(s.startswith("ACTUAL_OWNER_PLAN recovered origin policy-disabled {'register': 'RegisterCallableRetrySourceLocated'") for s in lines)
assert log.count("OneFile provenance ") == 5
assert log.count("STATIC_REJECTION_NO_PE") == 0
print("V19_OLD_GLOBALS_SCOPE_UNCHANGED",len(expected))
