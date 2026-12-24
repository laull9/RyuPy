"""Run the three originally successful wheel/named/cache cases, unchanged source."""
from pathlib import Path
source=Path(__file__).with_name("check.py")
text=source.read_text()
mark="# Reuse actual v32 old positive direct-globals source graph for private/public wheel preflight."
assert text.count(mark)==1
g={"__file__":str(source),"__name__":"exact_v33_positive_source"}
exec(compile(text[:text.index(mark)],str(source),"exec"),g)
print("V36_ORIGINAL_V33_THREE_ACTUAL_CONTROLS",flush=True)
