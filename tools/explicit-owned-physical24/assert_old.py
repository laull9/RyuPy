from pathlib import Path
import sys
log=Path(sys.argv[1]).read_text()
lines=log.splitlines()
expected=[
  "original_success CP312 0 b\"typed 42\\nstart ('old', 'orders', 'open', 1) ('old', 'orders', 1) ('old', 'audit', 'open', 1) True\\nowner True True True\\ndict ('dict', 'orders', 'tick', 2) dict ('dict', 'audit', 1)\\nmodule module ('module', 'orders', 2)\\nextra 13\\ndeleted\\nrestored ('restored', 'orders', 'done', 3)\\nmap-readonly\\ncells True True True True\\ncell-write ('restored', 'shifted', 'last', 41) ('restored', 'shifted', 41) ('restored', 'audit', 'control', 2)\\ncell-empty\\ncell-restore ('restored', 'ready', 41)\\n\" b''",
  "original_success CP39 0 b\"typed 42\\nstart ('old', 'orders', 'open', 1) ('old', 'orders', 1) ('old', 'audit', 'open', 1) True\\nowner True True True\\ndict ('dict', 'orders', 'tick', 2) dict ('dict', 'audit', 1)\\nmodule module ('module', 'orders', 2)\\nextra 13\\ndeleted\\nrestored ('restored', 'orders', 'done', 3)\\nmap-readonly\\ncells True True True True\\ncell-write ('restored', 'shifted', 'last', 41) ('restored', 'shifted', 41) ('restored', 'audit', 'control', 2)\\ncell-empty\\ncell-restore ('restored', 'ready', 41)\\n\" b''",
  "original_success JIT 0 b\"typed 42\\nstart ('old', 'orders', 'open', 1) ('old', 'orders', 1) ('old', 'audit', 'open', 1) True\\nmap-refused\\ncells True True True True\\ncell-write ('old', 'shifted', 'last', 41) ('old', 'shifted', 41) ('old', 'audit', 'control', 2)\\ncell-empty\\ncell-restore ('old', 'ready', 41)\\n\" b''",
  "original_success OneFile 0 b\"typed 42\\nstart ('old', 'orders', 'open', 1) ('old', 'orders', 1) ('old', 'audit', 'open', 1) True\\nmap-refused\\ncells True True True True\\ncell-write ('old', 'shifted', 'last', 41) ('old', 'shifted', 41) ('old', 'audit', 'control', 2)\\ncell-empty\\ncell-restore ('old', 'ready', 41)\\n\" b''",
  "ACTUAL_MOVED_CP_MATCH original_success False False JIT_MOVED True",
  "OLD_EXPLICIT_JIT success 0 b\"typed 42\\nstart ('old', 'orders', 'open', 1) ('old', 'orders', 1) ('old', 'audit', 'open', 1) True\\nowner True True True\\ndict ('dict', 'orders', 'tick', 2) dict ('dict', 'audit', 1)\\nmodule module ('module', 'orders', 2)\\nextra 13\\ndeleted\\nrestored ('restored', 'orders', 'done', 3)\\nmap-readonly\\ncell-refused\\n\" b''",
  "OLD_EXPLICIT_NESTED_STATIC_NO_PE success",
  "original_retry CP312 0 b\"typed 42\\nfailed 1\\nold ('old', 'orders', 'open', 1) ('old', 'orders', 1)\\nnew ('new', 'orders', 'open', 1) ('new', 'orders', 1) True\\ngeneration True True True True\\nmaps-live ('retired', 'orders', 'tick', 2) ('active', 'orders', 'tick', 2) active\\nold-deleted\\nindependent ('restored', 'orders', 'done', 3) ('active', 'orders', 'done', 3)\\ncell-generation True True True True\\ncell-live ('restored', 'aged', 'last', 51) ('active', 'orders', 'last', 4)\\n\" b''",
  "original_retry CP39 0 b\"typed 42\\nfailed 1\\nold ('old', 'orders', 'open', 1) ('old', 'orders', 1)\\nnew ('new', 'orders', 'open', 1) ('new', 'orders', 1) True\\ngeneration True True True True\\nmaps-live ('retired', 'orders', 'tick', 2) ('active', 'orders', 'tick', 2) active\\nold-deleted\\nindependent ('restored', 'orders', 'done', 3) ('active', 'orders', 'done', 3)\\ncell-generation True True True True\\ncell-live ('restored', 'aged', 'last', 51) ('active', 'orders', 'last', 4)\\n\" b''",
  "original_retry JIT 0 b\"typed 42\\nfailed 1\\nold ('old', 'orders', 'open', 1) ('old', 'orders', 1)\\nold-map-refused\\nretry-refused ('old', 'orders', 'still', 2)\\n\" b''",
  "original_retry OneFile 0 b\"typed 42\\nfailed 1\\nold ('old', 'orders', 'open', 1) ('old', 'orders', 1)\\nold-map-refused\\nretry-refused ('old', 'orders', 'still', 2)\\n\" b''",
  "ACTUAL_MOVED_CP_MATCH original_retry False False JIT_MOVED True",
  "OLD_EXPLICIT_JIT retry 0 b\"typed 42\\nfailed 1\\nold ('old', 'orders', 'open', 1) ('old', 'orders', 1)\\nnew ('new', 'orders', 'open', 1) ('new', 'orders', 1) True\\ngeneration True True True True\\nmaps-live ('retired', 'orders', 'tick', 2) ('active', 'orders', 'tick', 2) active\\nold-deleted\\nindependent ('restored', 'orders', 'done', 3) ('active', 'orders', 'done', 3)\\ncell-refused\\n\" b''",
  "OLD_EXPLICIT_NESTED_STATIC_NO_PE retry"
]
assert all(s in lines for s in expected),[s for s in expected if s not in lines]
for arm,abi in (("success","RegisterSourceLocated"),("retry","RegisterCallableRetrySourceLocated")):
    assert any(s.startswith("ACTUAL_OWNER_PLAN original_"+arm+" plugin policy-disabled {'register': '"+abi+"'") for s in lines)
assert log.count("OneFile provenance ")==2
print("OLD_NOFLAG_JIT_AOT_AND_EXPLICIT_REFUSALS_UNCHANGED",len(expected),flush=True)
