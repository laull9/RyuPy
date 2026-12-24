"""Exact representative existing receiver controls; no changes to fixture or oracle."""
from pathlib import Path
import runpy,sys
root=Path(__file__).resolve().parents[2]
source=root/"tests/validation/hybrid_native_owner_demand/check.py"
sys.path.insert(0,str(source.parent))
checker=runpy.run_path(str(source))
cases=checker["CASES"]
chosen={k:cases[k] for k in ("a_no_globals_explicit","static_class_consumer")}
cases.clear();cases.update(chosen)
sys.argv[0]=str(source)
checker["main"]()
