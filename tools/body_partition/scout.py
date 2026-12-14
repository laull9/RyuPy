"""Exclusive allocation scout; exactly one shipping source pin, detached copies only."""
import collections
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys

if not __debug__:
    raise SystemExit("assertions required")
ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools/recipe_semantics"))
import gate as g
import stage
import check
import review

PIN = "0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
TEMP = Path(os.environ["RUNNER_TEMP"])
WORK, OUT = TEMP / "body-work", TEMP / "results"
RT = Path("runtime/RyuPy.Runtime")
PHASES = "Envelope Build Parse Sort Format".split()
ORDER = ("SPD", "DPS", "PDS", "SDP", "DSP", "PSD")
TARGETS = {
    "PyCollectionOps.cs": ("8741138cb381a7fb00f9a72f124c124635c74027",
        "MakeTuple MakeList MakeDict MakeSet MakeSlice SetItem ListAppend ListExtend Contains Len ToSequence CallBuiltin"),
    "PyDict.cs": ("bb35b5d4668f141c1101fdbd1894fd1803ffd0cb", "Set"),
    "PyOps.cs": ("d56249321ed44c16e24ca5888ac97f722f632c57", "BoxInt Binary Compare Unary"),
    "PyPic.cs": ("efbe070c796a85383291c7fa7ce1062ee65b10c4", "Binary CallValue CallValue0 CallValue1 CallValue2 CallValue3"),
    "PyFunctionOwner.cs": ("74a541520d7ae59cb35444bfab926037d585358a",
        "CreateOwnedFunction CreateOwnedFunctionWithDeferredArguments"),
    "PyGenerator.cs": ("4f8eec3e8c67a6cd08e9fca0b1a55f37e6f71ab8", "PyGenerator"),
    "PyCallable.cs": ("2fab589a924119a4f2387089181f85c2ecd1cfad", "PyFunction"),
}


def blob(path):
    raw = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()


def locate(src, name):
    pat = r"^    public (?:static )?(?:[\w?\[\]]+ )?" + name + r"\([^)]*\)(?=\n    \{| =>)"
    matches = list(re.finditer(pat, src, re.M))
    assert len(matches) == (2 if name == "PyGenerator" else 1), name
    return matches


def wrap(src, name, labels, fn):
    for hit in reversed(locate(src, name)):
        start = hit.end()
        if src.startswith(" =>", start):
            end = src.index("\n    };", start) + 7 if "switch" in src[start:src.index("\n", start)] else src.index(";", start)+1
            body = "\n            return " + src[start+3:end].strip()
        else:
            end = src.index("\n    }", start) + 6
            body = src[start+6:end-6]
        assert "yield " not in body and "await " not in body
        labels.append([fn, hit.group().strip()])
        i = len(labels)-1
        src = src[:start]+"""
    {
        int __ticket = BatchProbe.Mark(%d);
        bool __failed = false;
        try
        {%s
        }
        catch { __failed = true; throw; }
        finally { BatchProbe.Unmark(__ticket, %d, __failed); }
    }""" % (i, body, i) + src[end:]
    return src


def prepare(folder, detailed):
    put = stage.put
    orig = (folder / "PyPicAttrs.cs").read_text()
    anchors = "HasDictC3Layout"
    assert orig.count(anchors) > 0
    for fn,(sha,_) in TARGETS.items():
        assert blob(folder/fn)==sha,fn
    stage.main(folder)
    masked = (folder / "PyPicAttrs.cs").read_text()
    before = """
        BatchProbe.Enter(BatchProbe.Op.Attribute);
        bool __probeFault = false;
        try
        {"""
    after = """
        }
        catch { __probeFault = true; throw; }
        finally { BatchProbe.Leave(BatchProbe.Op.Attribute, __probeFault); }"""
    assert put(put(masked, before, ""), after, "") == orig
    assert masked.count(anchors) == orig.count(anchors)
    for name in ("BatchProbe.cs", "BatchBody.cs"):
        f = folder / name
        src = f.read_text()
        first, last = src.index("#if "), src.index("#endif")+6
        src = src[:first] + "#if !BATCH_BODY_DIAG || EXPERIMENTAL_TEXT_COORDINATES\n#error diagnostic flags\n#endif" + src[last:]
        if name == "BatchProbe.cs":
            for a,b in [
                ("if (Target is not null) AppDomain", "if (Target is not null) Calibrate();\n        if (Target is not null) AppDomain"),
                ("c.Bytes += mem - memory;", "c.Bytes += mem - memory;\n        if (sampling && Stack[top] == (int)Op.Body) Charge(mem - memory);"),
                ("if (depth == 1 && !active", "if (Markdown) { MarkdownLine(depth, line); return; }\n        if (depth == 1 && !active"),
                ("if (top != 0 || !done", "if (top != 0 || sp != 0 || !done"),
                ("if (Detail)\n            for (int i = oldDepth", """if (Markdown && newDepth < 2)
        {
            if (!CheckThread() || oldDepth != 2 || newDepth != 1 || top != 0 || sp != 0)
            { Fail("markdown-exit"); return; }
            Tick();
            Allocated[0] = memory - Allocated[0];
            Total[0] = last - Total[0];
            active = false;
            request++;
            return;
        }
        if (Detail)
            for (int i = oldDepth"""),
                ("if (ParseActive && op == Op.Body)", 'if (sp > 0 && Marks[sp-1].Depth >= top) { Fail("stranded"); return; }\n        if (ParseActive && op == Op.Body)'),
                ("if (active || top != 0)", "if (active || top != 0 || sp != 0 || enters != exits)"),
                ("if (request is not (17 or 25 or 73))", "if (Markdown ? request != 1 : request is not (17 or 25 or 73))"),
                ('w.WriteBoolean("coordinates", true);','w.WriteBoolean("coordinates", false);\n            SideDump(w);'),
            ]:
                src = put(src, a, b)
        f.write_text(src)
    (folder / "BodyPartition.cs").write_text(put((HERE / "BodyPartition.cs.txt").read_text(), "@DETAIL@", str(detailed).lower()))
    labels = [["", "residual"]]
    if detailed:
        for name,(_,methods) in TARGETS.items():
            path = folder/name
            src = path.read_text()
            for method in methods.split():
                src = wrap(src, method, labels, name)
            path.write_text(src)
        assert len(labels)==29
        g.save(OUT / "labels.json", labels)


def verify_source(root):
    files = subprocess.check_output(["git","ls-tree","-r","-z",PIN,"--",str(RT),"runtime/Directory.Build.props"]).decode().split("\0")
    expected = {x.split("\t")[1]:x.split("\t")[0].split()[2] for x in files if x}
    actual = {p.relative_to(root).as_posix():blob(p) for p in root.rglob("*") if p.is_file() and not p.is_symlink() and p.stat().st_nlink==1}
    assert expected == actual


def build():
    assert g.run.revision("HEAD")==PIN and g.run.REPO==ROOT
    assert sys.version_info[:3]==(3,12,13) and not any(k.startswith("RYUPY_") for k in os.environ)
    assert blob(stage.HERE/"stage.py")=="459deabd81e6c71eaec04ba4f911805d8cdef41c"
    assert stage.BLOBS["PyPicAttrs.cs"]=="25c6304e61b899a6a78843c0fcef65deeec3d50d"
    stage.BLOBS["PyPicAttrs.cs"]="9bcdeca157808e450526ad2083761aff45cd061a"
    runtimes = {}
    for arm in "SPD":
        root = WORK/arm
        shutil.copytree(WORK/"stock", root)
        verify_source(root)
        args = ["dotnet","build",root/RT,"-c","Release","-m:1","-p:ExperimentalTextCoordinates=false"]
        if arm != "S":
            prepare(root/RT, arm=="D")
            edits = []
            for p in sorted((root/RT).glob("*.cs")):
                f = WORK/"stock"/RT/p.name
                if not f.exists() or p.read_bytes()!=f.read_bytes():
                    edits.extend(difflib.unified_diff(f.read_text().splitlines(True) if f.exists() else [],
                                                     p.read_text().splitlines(True), "stock/"+p.name, arm+"/"+p.name))
            (OUT/(arm+".diff")).write_text("".join(edits))
            target = root/"diag.targets"
            target.write_text("<Project><PropertyGroup><DefineConstants>$(DefineConstants);BATCH_BODY_DIAG</DefineConstants></PropertyGroup></Project>")
            args.append(f"-p:CustomAfterMicrosoftCommonTargets={target}")
        for profile in ("out","codec"):
            path=WORK/(profile if arm=="S" else profile+arm)
            assert not path.exists()
            cmd=args+["--artifacts-path",path,"-p:RyuPyNativeCodecFile="+str(profile=="codec").lower()]
            subprocess.run(cmd,check=True)
            dll=path/"bin/RyuPy.Runtime/release"/g.DLL
            assert dll.is_file() and not dll.is_symlink()
            runtimes[arm,profile]=dll
    assert len(set(map(g.sha,runtimes.values())))==6
    verify_source(WORK/"stock")
    g.save(OUT/"inputs.json",dict(base=PIN,driver=os.environ["GITHUB_SHA"],cli=g.sha(g.CLI),coordinates=False,
          runtimes={a+"-"+p:g.sha(v) for (a,p),v in runtimes.items()},timing=None,promotion=False))
    return runtimes


def verify(doc, md, arm, pid, nonce, steps=64):
    assert doc["pid"]==pid and doc["nonce"]==nonce and doc["error"] is None, doc.get("error")
    assert doc["ops"] is True and doc["markdown"] is md and doc["side"] is (arm=="D")
    assert doc["hot"]==0 and doc["negative"]>0 and doc["direct"]==doc["instrumented"]>0
    assert doc["coordinates"] is False and doc["parse_body_version"]==1
    rows=doc["rows"]
    defs=doc["definitions"]
    assert defs and [r[0] for r in defs]==list(range(1,len(defs)+1))
    if md:
        row,=rows
        assert row["markers"]==[1,0,0,0,0,] and row["ordinal"]==0 and row["tid"]>0
        assert all(c[0]=="Envelope" and c[2]>=0 and c[3]>=0 and c[4]==c[5]>=c[6]>=0 for c in row["cells"])
        assert len({c[1] for c in row["cells"]})==len(row["cells"])
        assert sum(c[3] for c in row["cells"])==row["bytes"]>0
        assert sum(c[2] for c in row["cells"])==row["ticks"]>0
        assert any(c[1]=="Body" and c[4]>0 for c in row["cells"])
    else:
        assert len(rows)==steps+9
        review.ledger(doc)
    scope=collections.Counter()
    parts=collections.Counter()
    calls=collections.Counter()
    parse=collections.Counter()
    seen=set()
    byphase=collections.Counter()
    known=collections.Counter()
    for i,row in enumerate(rows):
        for phase,op,t,size,ent,ext,fault in row["cells"]:
            if op=="Body":
                scope[i,PHASES.index(phase)] += size
    labels=g.read(OUT/"labels.json")
    for i,phase,frame,key,ent,ext,fault,amount in doc["parts"]:
        assert (i,phase,frame,key) not in seen
        seen.add((i,phase,frame,key))
        assert 0<=i<len(rows) and 0<=phase<5 and 0<=frame<=len(defs) and 0<=key<len(labels)
        assert ent==ext>=fault>=0 and amount>=0 and (ent>0)==bool(key)
        byphase[i,phase]+=amount
        if phase==2:
            parse[i,frame]+=amount
        parts[key]+=amount
        if frame:
            known[key]+=amount
        calls[key]+=ent
    assert sum(calls.values())==doc["enters"]==doc["exits"]
    assert sum(r[-2] for r in doc["parts"])==doc["throws"]
    if arm=="D":
        assert doc["peak"]>0 and doc["enters"]>0 and byphase==scope
        if not md:
            want=collections.Counter({(i,k):size for i,bill in enumerate(doc["parse_body"]) for k,_,_,size in bill})
            assert parse==want
    else:
        assert not doc["parts"] and doc["peak"]==0
    return dict(total=sum(r["bytes"] for r in rows),body=sum(scope.values()),parts=parts,known=known,calls=calls,
                primary=[[(c[0],c[1],c[4],c[5],c[6]) for c in row["cells"] if c[4] or c[5]] for row in rows])


def batch(batchctx, runtimes, arm, tag, steps=64):
    dist,original,images=batchctx
    runtime=runtimes[arm,"out"]
    expected=g.exchange(dist,original,runtime)
    try:
        subprocess.run([sys.executable,"-IBS",WORK/"checked.py",tag,str(steps),"off" if arm=="S" else "ops"],
                       cwd=WORK,timeout=90,check=True)
    finally:
        if (WORK/tag).is_dir():
            shutil.copytree(WORK/tag,OUT/tag)
    info=g.read(OUT/tag/"receipt.json")
    assert info["DOTNET_TieredCompilation"]=="0"
    assert g.freeze(dist)==expected and info["mapped"]=={**images,g.DLL:g.sha(runtime)}
    assert info["seeds"]==check.SEEDS[:9+steps]
    assert (OUT/tag/"stdout").read_bytes()==b"".join((OUT/"cp/stdout").read_bytes().splitlines(True)[:9+steps])
    trace=OUT/tag/"probe.json"
    assert trace.exists()==(arm!="S")
    if arm!="S":
        return verify(g.read(trace),False,arm,info["pid"],info["nonce"],steps)


def markdown(context,runtimes,arm,tag):
    (m,exe,app,dll,child,cwd),initial,mapped=context
    runtime=runtimes[arm,"codec"]
    expected=g.exchange(exe.parent,initial,runtime)
    evidence=OUT/tag
    evidence.mkdir()
    trace=evidence/"probe.json"
    nonce=secrets.token_hex(16)
    env=dict(child,DOTNET_TieredCompilation="0")
    if arm!="S":
        env.update(RYUPY_BATCH_TRACE=str(trace),RYUPY_BATCH_OPS="1",RYUPY_BATCH_MD="1",RYUPY_BATCH_NONCE=nonce)
    status,html=m.loader_witness(exe,app,dll,env,cwd)
    assert status==(0,b"",b"") and g.freeze(exe.parent)==expected
    assert html==(OUT/"markdown/off.html").read_bytes()
    wanted=json.loads(json.dumps(mapped))
    wanted[g.DLL][2]=g.sha(runtime)
    assert json.loads(json.dumps(m.last_maps["mapped"]))==wanted
    g.save(evidence/"receipt.json",dict(**m.last_maps,nonce=nonce,html=m.sha(html),DOTNET_TieredCompilation=env["DOTNET_TieredCompilation"]))
    (evidence/"output.html").write_bytes(html)
    assert trace.exists()==(arm!="S")
    if arm!="S":
        return verify(g.read(trace),True,arm,m.last_maps["pid"],nonce)


def summarize(records):
    p,d=records["P"],records["D"]
    assert len(p)==len(d)==len(ORDER)
    assert all(row["primary"]==p[0]["primary"] for row in p+d)
    assert all(row["calls"]==d[0]["calls"] for row in d)
    delta=max(abs(x["total"]-y["total"]) for x,y in zip(p,d))
    total=min(x["total"] for x in p+d)
    body_delta=max(abs(x["body"]-y["body"]) for x,y in zip(p,d))
    assert max(delta,body_delta)*100<=total, ("observer disturbance",delta,body_delta,total)
    eligible=[]
    for key in d[0]["calls"]:
        amount=min(x["known"][key] for x in d)
        if key and amount>=10*max(delta,body_delta) and all(x["known"][key]*20>=x["total"] for x in d):
            eligible.append(key)
    return dict(primary=[x["total"] for x in p],detail=[x["total"] for x in d],
                body=[x["body"] for x in d],max_delta=delta,max_body_delta=body_delta,
                calls=d[0]["calls"],parts=[x["parts"] for x in d],known=[x["known"] for x in d],eligible=eligible)


def main():
    runtimes=build()
    code=stage.put((stage.HERE/"check.py").read_text(),'doc["coordinates"] is True','doc["coordinates"] is False')
    code=stage.put(code, '    receipt = {"argv":', '''    assert mode in ("off", "ops")
    env["DOTNET_TieredCompilation"]="0"
    receipt = {"DOTNET_TieredCompilation":env["DOTNET_TieredCompilation"],"argv":''')
    (WORK/"checked.py").write_text(code)
    g.save(OUT/"protocol.json",dict(scope="JIT diagnostic only; non-default tiering; CP and initial loader preflight unchanged",
        DOTNET_TieredCompilation="0",prior="49235169121 refused; no pooling",order=ORDER))
    batchctx=g.stock_batch(WORK,OUT)
    assert batchctx[2][g.DLL]==g.sha(runtimes["S","out"])
    mdctx=g.stock_markdown(WORK,OUT/"markdown")
    assert mdctx[2][g.DLL][2]==g.sha(runtimes["S","codec"])
    for steps in (8,16):
        batch(batchctx,runtimes,"D","prefix"+str(steps),steps)
    result={}
    all_records={}
    for name,run,context in [("batch",batch,batchctx),("md",markdown,mdctx)]:
        records={"P":[],"D":[]}
        for i,order in enumerate(ORDER):
            for arm in order:
                tag=f"{name}-{i}-{arm}"
                print(tag,flush=True)
                row=run(context,runtimes,arm,tag)
                if arm!="S":
                    records[arm].append(row)
        all_records[name]=records
    # Both complete cohorts before any prefix, disturbance, or eligibility test.
    for name,records in all_records.items():
        if name=="batch":
            for n in (8,16):
                short=g.read(OUT/f"prefix{n}/probe.json")
                full=g.read(OUT/"batch-0-D/probe.json")
                assert short["definitions"]==full["definitions"]
                assert sorted(short["parts"])==sorted(r for r in full["parts"] if r[0]<n+9)
        result[name]=summarize(records)
        g.save(OUT/(name+"-summary.json"),result[name])
    result["common"]=sorted(set(result["batch"]["eligible"]) & set(result["md"]["eligible"]))
    result.update(timing=None,stock_scope_allocations=None,promotion=False,dynamic_execution="unverified",
                  scope="current-thread JIT TieredCompilation=0 diagnostic only, 73 requests and Markdown run:145 to run exit; identity-known frame bytes only for eligibility")
    g.save(OUT/"scout.json",result)


if __name__=="__main__":
    main()
