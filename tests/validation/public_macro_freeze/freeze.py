"""Non-timed, bounded one-shot official public aggregate/station data freeze.
No personal or account records. Original public title/station identifiers stay only in transient projection memory; only dense IDs and measurements are retained."""
import collections,datetime,gzip,hashlib,json,os,pathlib,platform,sys,urllib.parse,urllib.request
P=pathlib.Path
WORK=P(os.environ["WORKROOT"]);OUT=WORK/"receipts";OUT.mkdir()
SOURCE=sys.argv[1]
LIMIT_COMPRESSED=256*1024*1024
LIMIT_EXPANDED=3*1024*1024*1024
LIMIT_LINE=16*1024
LIMIT_PROJECTED=512*1024*1024
LIMIT_ROWS=5_000_000
def H(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def write(path,data):
    path.write_text(json.dumps(data,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
def download(url,name):
    # Endpoints fixed below. No alternate mirror or retry after refusal.
    p=WORK/name
    u=urllib.parse.urlsplit(url);assert u.scheme=="https" and u.hostname in ("dumps.wikimedia.org","www.ncei.noaa.gov")
    req=urllib.request.Request(url,headers={"User-Agent":"RyuPy-public-aggregate-validation/1.0","Accept-Encoding":"identity"})
    digest=hashlib.sha256();size=0
    with urllib.request.urlopen(req,timeout=180) as r,p.open("xb") as f:
        assert r.status==200 and r.geturl()==url,("unexpected response status or endpoint",r.status,r.geturl())
        length=r.headers.get("Content-Length")
        if length is not None:assert 0<int(length)<=LIMIT_COMPRESSED
        headers={k:r.headers.get(k) for k in ("Content-Length","Last-Modified","ETag","Content-Type")}
        while True:
            b=r.read(1<<20)
            if not b:break
            size+=len(b);assert size<=LIMIT_COMPRESSED
            digest.update(b);f.write(b)
    assert size>0 and (length is None or int(length)==size)
    assert H(p)==digest.hexdigest()
    receipt={"origin_url":url,"actual_final_url":url,"sha256":digest.hexdigest(),"archive_bytes":size,"headers":headers}
    print("PUBLIC_ARCHIVE_FIXED",json.dumps(receipt,sort_keys=True),flush=True)
    return p,receipt
def lines(path,stats):
    size=0
    with gzip.open(path,"rb") as f:
        while True:
            line=f.readline(LIMIT_LINE+1)
            if not line:break
            size+=len(line);assert size<=LIMIT_EXPANDED and len(line)<=LIMIT_LINE
            stats["all_lines"]+=1
            assert line.endswith(b"\n"),("missing newline",stats["all_lines"])
            yield line.rstrip(b"\r\n")
    stats["expanded_bytes"]=size
def projection(p,counts,columns):
    assert p.is_file()
    size=p.stat().st_size;assert 0<size<=LIMIT_PROJECTED
    digest=hashlib.sha256();n=0;totals=[0]*columns
    with p.open("rb") as f:
        for line in f:
            assert line.endswith(b"\n")
            values=tuple(map(int,line.rstrip(b"\n").split(b"\t")))
            assert len(values)==columns and str(values[0]).encode()==line.split(b"\t")[0]
            for k,v in enumerate(values):totals[k]+=v
            n+=1;digest.update(line)
    assert n==counts["projected_rows"] and 0<n<=LIMIT_ROWS and digest.hexdigest()==H(p)
    return {"name":p.name,"sha256":digest.hexdigest(),"bytes":size,"rows":n,"column_sums":totals}
def traffic():
    # Fixed before any source read/timing; source filename denotes UTC END of interval.
    intervals=("20240102-000000","20240102-010000","20240102-020000","20240102-030000")
    ids={};groups=[]
    for g,stamp in enumerate(intervals):
        filename="pageviews-"+stamp+".gz"
        path,receipt=download("https://dumps.wikimedia.org/other/pageviews/2024/2024-01/"+filename,filename)
        stats=collections.Counter();seen=set();page_ids=set();p=OUT/("traffic-"+str(g)+".tsv")
        with p.open("xb") as f:
            for line in lines(path,stats):
                row=line.split(b" ")
                assert len(row)==4,("hour row field count",g,stats["all_lines"])
                domain,title,views,total_response=row
                assert views.isdigit() and total_response.isdigit(),("hour row numeric field",g,stats["all_lines"])
                if domain not in (b"en",b"en.m"):stats["other_domain"]+=1;continue
                if title==b"-":stats["unknown_title"]+=1;continue
                assert title,("missing title field",g,stats["all_lines"])
                device=0 if domain==b"en" else 1
                page=ids.get(title)
                if page is None:
                    page=len(ids)+1;ids[title]=page
                    assert len(ids)<=4*LIMIT_ROWS
                marker=(page,device)
                assert marker not in seen,("duplicate page + domain in hour",g,stats["all_lines"])
                seen.add(marker);page_ids.add(page)
                count=int(views)
                assert 0<=count<=2**63-1
                f.write(f"{page}\t{device}\t{count}\n".encode("ascii"))
                stats["projected_rows"]+=1;stats["total_views"]+=count;stats["device"+str(device)+"_rows"]+=1
                stats["device"+str(device)+"_views"]+=count
                assert stats["projected_rows"]<=LIMIT_ROWS
            assert stats["projected_rows"]+stats["unknown_title"]+stats["other_domain"]==stats["all_lines"]
        q=projection(p,stats,3)
        assert q["column_sums"][2]==stats["total_views"]
        assert q["column_sums"][1]==stats["device1_rows"]
        group={"window_end_utc":stamp,"archive":receipt,"counts":dict(stats),"distinct_pages":len(page_ids),"projection":q}
        groups.append(group)
        print("PUBLIC_TRAFFIC_GROUP",json.dumps(group,sort_keys=True),flush=True)
        path.unlink() # own transient original archive, exact digest retained
    return {"schema":1,"dataset":"Wikimedia hourly aggregate pageviews","format_reference":"https://wikitech.wikimedia.org/wiki/Analytics/Data/Pageviews",
        "domain_scope":"en and en.m only, unknown title '-' separately counted; exact original row order",
        "projection_schema":["dense_page_id","device_0_desktop_1_mobile","view_count"],"distinct_page_ids_all_groups":len(ids),"groups":groups,
        "natural_dose":"anchor=whole group 0; N/2N/3N add whole distinct subsequent groups 1,2,3 (no repetition or timing-picked data)",
        "no_raw_titles_retained":True}
def weather():
    # Four equal-length adjacent 28-day natural reporting windows, selected before any source read.
    first=datetime.date(2020,1,1);bounds=[first+datetime.timedelta(days=28*k) for k in range(5)]
    assert bounds[-1]==datetime.date(2020,4,22)
    date_to_group={int((first+datetime.timedelta(days=k)).strftime("%Y%m%d")):k//28 for k in range(112)}
    path,receipt=download("https://www.ncei.noaa.gov/pub/data/ghcn/daily/by_year/2020.csv.gz","2020.csv.gz")
    stats=collections.Counter();work=[collections.Counter() for _ in range(4)]
    ids={};seen=[set() for _ in range(4)];station_sets=[set() for _ in range(4)]
    paths=[OUT/("weather-"+str(g)+".tsv") for g in range(4)]
    fs=[p.open("xb") for p in paths]
    try:
        for line in lines(path,stats):
            row=line.split(b",")
            assert len(row)==8,("year row field count",stats["all_lines"])
            ident,date,element,value,mflag,qflag,sflag,obstime=row
            assert len(ident)==11 and len(date)==8 and date.isdigit(),("year row key",stats["all_lines"])
            if not ident.startswith(b"US"):stats["other_country"]+=1;continue
            if element not in (b"TMIN",b"TMAX"):stats["other_element"]+=1;continue
            g=date_to_group.get(int(date))
            if g is None:stats["outside_windows"]+=1;continue
            q=work[g];q["selected_rows_before_quality"]+=1
            if qflag:q["flagged"]+=1;continue
            val=int(value)
            if val==-9999:q["missing"]+=1;continue
            assert -10000<val<10000,("implausible encoded value",stats["all_lines"])
            station=ids.get(ident)
            if station is None:
                station=len(ids)+1;ids[ident]=station
            d=int(date);typ=0 if element==b"TMIN" else 1
            key=(station,d,typ)
            assert key not in seen[g],("duplicate qualified station day element",g,stats["all_lines"])
            seen[g].add(key);station_sets[g].add(station)
            fs[g].write(f"{station}\t{d}\t{typ}\t{val}\n".encode("ascii"))
            q["projected_rows"]+=1;q["temperature_tenths_C_sum"]+=val;q["element"+str(typ)+"_rows"]+=1
            assert q["projected_rows"]<=LIMIT_ROWS
    finally:
        for f in fs:f.close()
    assert stats["other_country"]+stats["other_element"]+stats["outside_windows"]+sum(x["selected_rows_before_quality"] for x in work)==stats["all_lines"]
    groups=[]
    for g,p in enumerate(paths):
        q=work[g]
        assert q["projected_rows"]+q["flagged"]+q["missing"]==q["selected_rows_before_quality"]
        pr=projection(p,q,4)
        assert pr["column_sums"][2]==q["element1_rows"] and pr["column_sums"][3]==q["temperature_tenths_C_sum"]
        complete=sum(1 for a,d,t in seen[g] if t==0 and (a,d,1) in seen[g])
        group={"start":bounds[g].isoformat(),"end_exclusive":bounds[g+1].isoformat(),"counts":dict(q),
               "stations":len(station_sets[g]),"complete_station_days":complete,"projection":pr}
        groups.append(group)
        print("PUBLIC_WEATHER_GROUP",json.dumps(group,sort_keys=True),flush=True)
    path.unlink()
    return {"schema":1,"dataset":"NOAA Global Historical Climatology Network Daily, by_year 2020","archive":receipt,
        "format_reference":"https://www.ncei.noaa.gov/pub/data/ghcn/daily/by_year/readme-by_year.txt",
        "units_reference":"https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt",
        "source_mutable_daily":"freeze exact compressed bytes now; future build uses projection digest, no re-download",
        "scope":"all rows US station only TMIN/TMAX with empty quality flag and not missing (-9999); excluded counts retained",
        "projection_schema":["dense_station_id","YYYYMMDD","element_0_TMIN_1_TMAX","temperature_tenths_C"],
        "total_source_counts":dict(stats),"distinct_station_ids_all_groups":len(ids),"groups":groups,
        "natural_dose":"anchor=whole group 0; N/2N/3N add whole distinct subsequent 28-day groups 1,2,3, no repetition or timing-picked data",
        "no_station_metadata_or_identifiers_retained":True}
assert SOURCE in ("traffic","weather")
receipt=traffic() if SOURCE=="traffic" else weather()
receipt["timing_performed"]=False
receipt["reference_python"]=platform.python_version()
receipt["bounded_limits"]={"compressed":LIMIT_COMPRESSED,"expanded":LIMIT_EXPANDED,"line":LIMIT_LINE,"projected":LIMIT_PROJECTED,"rows_per_group":LIMIT_ROWS}
write(OUT/"dataset-lock.json",receipt)
print("PUBLIC_FREEZE_COMPLETE",SOURCE,H(OUT/"dataset-lock.json"),flush=True)
