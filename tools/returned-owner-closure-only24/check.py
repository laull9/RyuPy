import runpy
import sys
from pathlib import Path
here=Path(__file__).resolve().parent
old=here.parent/"v16-static-globals24/check.py"
source=old.read_text()
a='    if sdk != "10.0.403":'
b='    if sdk != "10.0.404":'
assert source.count(a)==source.count("10.0.403")==1
checker=old.with_name("check_sdk404.py");checker.write_text(source.replace(a,b))
ns=runpy.run_path(str(checker))
cli,cp39,sha=sys.argv[1:]
files={name:(here/name).read_text() for name in ("origin.py","relay.py","ledger.py")}
ns["trial"]("flow_old_closure_only",Path(cli),cp39,sha,files,(here/"closure_only.py").read_text())
