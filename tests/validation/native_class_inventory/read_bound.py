import pathlib,os
lines=(pathlib.Path(os.environ["CLASS_RECEIPT"])/"tomli-linked-class-effects.txt").read_text().splitlines()
selected=False
for l in lines:
    if l.startswith("FN "):
        selected=l.startswith("FN Idx::<Function>(7)") or l.startswith("FN Idx::<Function>(13)")
    if selected:print("ACTUAL_BOUND_RECEIPT",l)
