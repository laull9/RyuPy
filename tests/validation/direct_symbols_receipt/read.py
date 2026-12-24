import json,pathlib,os
root=pathlib.Path(os.environ["CLASS_RECEIPT"])
for arm,expected in (("package",14946672),("default",35967601)):
    r=json.loads((root/(arm+"-receipt.json")).read_text());inv=r["inventory"]
    total=sum(x["size"] for x in inv.values())
    assert total==r["dist_B"]==expected
    dbg,=[x for n,x in inv.items() if n.endswith(".dbg")]
    print("ACTUAL_DIRECT_NATIVE_SYMBOL_INVENTORY",arm,"total_B",total,"exe_B",r["executable_B"],"dbg_B",dbg["size"],"dbg_raw_fraction",dbg["size"]/total,"non_debug_B",total-dbg["size"],"separate_kit_total_unchanged",total)
    for n,row in sorted(inv.items()):print("ACTUAL_DIRECT_FILE",arm,n,row["role"],row["size"],row["sha256"])
print("READ_ONLY_ACTUAL_BYTE_CLASSIFICATION no removal, no new distribution, no runtime claim")
