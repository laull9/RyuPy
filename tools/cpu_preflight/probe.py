SRC="#include <linux/perf_event.h>\n#include <sys/syscall.h>\n#include <sys/ioctl.h>\n#include <sys/mman.h>\n#include <unistd.h>\n#include <cstdio>\n#include <cstring>\n#include <cerrno>\n#include <ctime>\n#include <cstdlib>\n#include <cstdint>\n#include <inttypes.h>\n#include <sched.h>\nusing U=uint64_t;\n[[noreturn]] static void fail(const char* what){\n  int e=errno;fprintf(stderr,\"ERROR %s %d %s\\n\",what,e,strerror(e));exit(75);\n}\nstatic U now(){\n  timespec x{}; if(clock_gettime(CLOCK_MONOTONIC,&x))fail(\"clock\");\n  return U(x.tv_sec)*1000000000+x.tv_nsec;\n}\nnamespace leaf {\n__attribute__((noinline,noclone)) U busy(U rounds) {\n  U a=0x0123456789abcdefULL;\n  for(U i=0;i<rounds;i++) { a^=a<<13; a^=a>>7; a^=a<<17; }\n  return a;\n}\n}\nint main(int argc,char**argv){\n  bool on=argv[1][0]=='B';\n  fprintf(stderr,\"START %d %d\\n\",getpid(),sched_getcpu());\n  char buf[8192]; auto m=fopen(\"/proc/self/maps\",\"r\");if(!m)fail(\"maps\");\n  while(fgets(buf,sizeof(buf),m))if(strstr(buf,\"/ownleaf\"))fprintf(stderr,\"MAP %s\",buf);\n  fclose(m);\n  int fd=-1; auto p=(size_t)sysconf(_SC_PAGESIZE);\n  perf_event_mmap_page* meta=nullptr;\n  if(on){\n    perf_event_attr a{};\n    a.type=PERF_TYPE_SOFTWARE; a.size=sizeof(a); a.config=PERF_COUNT_SW_CPU_CLOCK;\n    a.sample_period=5000000;a.sample_type=PERF_SAMPLE_IP|PERF_SAMPLE_TID|PERF_SAMPLE_TIME;\n    a.disabled=1;a.exclude_kernel=1;a.exclude_hv=1;\n    a.use_clockid=1; a.clockid=CLOCK_MONOTONIC;\n    fd=syscall(SYS_perf_event_open,&a,0,-1,-1,PERF_FLAG_FD_CLOEXEC);\n    if(fd<0)fail(\"perf_event_open\");\n    meta=(perf_event_mmap_page*)mmap(nullptr,17*p,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);\n    if(meta==MAP_FAILED)fail(\"mmap\");\n    if(ioctl(fd,PERF_EVENT_IOC_ENABLE,0))fail(\"enable\");\n  }\n  U t0=now(),result=leaf::busy(strtoull(argv[2],nullptr,10)),t1=now();\n  if(usleep(100000))fail(\"sleep\");\n  U t2=now();\n  if(on && ioctl(fd,PERF_EVENT_IOC_DISABLE,0))fail(\"disable\");\n  fprintf(stderr,\"END %d %\" PRIu64 \" %\" PRIu64 \" %\" PRIu64 \"\\n\",sched_getcpu(),t0,t1,t2);\n  if(on){\n    U top=__atomic_load_n(&meta->data_head,__ATOMIC_ACQUIRE);\n    fprintf(stderr,\"BYTES %\" PRIu64 \"\\n\",top);\n    if(meta->data_offset!=p||meta->data_size!=p*16||top>p*16 || meta->data_tail)return 76;\n    for(U pos=0;pos<top;){\n      struct record { perf_event_header h;U ip;uint32_t pid,tid;U t; };\n      record r{};if(top-pos<sizeof(r.h))return 77;\n      auto at=(char*)meta+p+pos;memcpy(&r.h,at,sizeof(r.h));\n      if(r.h.type!=PERF_RECORD_SAMPLE||r.h.size!=sizeof(r)||top-pos<sizeof(r)){\n        fprintf(stderr,\"BADTYPE %u %u\\n\",r.h.type,r.h.size);return 78;\n      }\n      memcpy(&r,at,sizeof(r));\n      fprintf(stderr,\"IP %u %u %u %\" PRIx64 \" %\" PRIu64 \"\\n\",r.h.misc,r.pid,r.tid,r.ip,r.t);\n      pos+=r.h.size;\n    }\n    munmap(meta,17*p);close(fd);\n  }\n  printf(\"%016\" PRIx64 \"\\n\",result);\n}\n"
import hashlib,os,platform,tempfile,subprocess as sp,json,re,statistics,time,sys
from pathlib import Path
assert __debug__ and platform.machine()=='x86_64'
def shell(*args):return sp.check_output(args,stderr=sp.STDOUT,text=True)
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def bid(path):return re.search(r'Build ID: (\w+)',shell('readelf','-n',path))[1]
def read(path):
 try:return Path(path).read_text().strip()
 except OSError:return None
mask=(1<<64)-1
def shift(v):
 v^=(v<<13)&mask;v^=v>>7;return v^((v<<17)&mask)
def mat(m,x):
 y=0
 for k in range(64):
  if x>>k&1:y^=m[k]
 return y
def ref(n):
 v=0x0123456789abcdef;m=list(map(shift,(1<<i for i in range(64))))
 while n:
  if n&1:v=mat(m,v)
  m=[mat(m,t) for t in m];n>>=1
 return '%016x\n'%v
cpu=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpu})
def noise():
 st={l.split()[0]:int(l.split()[8]) for l in read('/proc/stat').splitlines() if l.split()[0] in ('cpu','cpu'+str(cpu))}
 st['cg']=read('/sys/fs/cgroup/cpu.stat')
 return st
def run(mode,i):
 path='record'+str(i)
 with open(path,'wb') as err,open(path+'.out','wb') as out:
  t=time.monotonic_ns()
  pid=os.posix_spawn('./ownleaf',['./ownleaf',mode,str(N)],{'LC_ALL':'C'},file_actions=[(os.POSIX_SPAWN_DUP2,out.fileno(),1),(os.POSIX_SPAWN_DUP2,err.fileno(),2)])
  c,status,u=os.wait4(pid,0)
  wall=(time.monotonic_ns()-t)//1000
  assert c==pid
 lines=read(path).splitlines()
 r=dict(mode=mode,pid=pid,exit=os.waitstatus_to_exitcode(status),status=status,user=round(1e6*u.ru_utime),sys=round(1e6*u.ru_stime),wall=wall,raw=lines,output=Path(path+'.out').read_text(),sha=sha('ownleaf'))
 r['cpu']=r['user']+r['sys']
 if status:return r
 assert lines[0]=='START %s %s'%(pid,cpu)
 end,=[l for l in lines if l.startswith('END ')]
 core,t0,t1,t2=map(int,end.split()[1:]);assert core==cpu and t0<t1<t2
 if mode=='A':return r
 base=next(int(l.split()[1].split('-')[0],16) for l in lines if l.startswith('MAP ') and int(l.split()[3],16)==0)
 code=[tuple(int(x,16) for x in l.split()[1].split('-')) for l in lines if l.startswith('MAP ') and 'x' in l.split()[2]]
 ips=[];idle=0;bad=0;last=0
 for l in lines:
  if not l.startswith('IP '):continue
  _,misc,proc,tid,ip,ts=l.split();a=int(ip,16);t=int(ts)
  if int(misc)&7!=2 or int(proc)!=pid or int(tid)!=pid or not (last<=t and t0<=t<=t2):bad+=1
  last=t
  idle+=t1<=t<=t2
  ips.append(hex(a-base) if any(lo<=a<hi for lo,hi in code) else '0x0')
 syms={}
 for v in sorted(set(ips)):
  syms[v]=shell('addr2line','-Cf','-e','ownleaf.dbg',v).strip()
 hits=sum(syms[v].startswith('leaf::busy(') and 'ownleaf.cpp:' in syms[v] for v in ips)
 r.update(symbols=syms,idle=idle,n=len(ips),hits=hits,bad=bad)
 return r
N=175000000
with tempfile.TemporaryDirectory(prefix='leaf-') as d:
 os.chdir(d)
 Path('ownleaf.cpp').write_text(SRC)
 shell('g++','-std=c++17','-g','-O2','-fPIE','-pie','-Wl,--build-id=sha1','ownleaf.cpp','-o','ownleaf')
 shell('objcopy','--only-keep-debug','ownleaf','ownleaf.dbg')
 shell('objcopy','--strip-debug','ownleaf')
 assert bid('ownleaf')==bid('ownleaf.dbg')
 expected=ref(N)
 data=dict(kernel=platform.release(),paranoid=read('/proc/sys/kernel/perf_event_paranoid'),pin=cpu,compiler=shell('g++','--version').splitlines()[0],addr=shell('addr2line','--version').splitlines()[0],reference=expected,hashes={x:sha(x) for x in ['ownleaf','ownleaf.cpp','ownleaf.dbg']},build_id=bid('ownleaf'),rows=[],before=noise())
 try:
  for i,mode in enumerate('ABBA'+'BAAB'):
   r=run(mode,i);data['rows'].append(r)
   if r['status']:break
  data['after']=noise()
  rows=data['rows']
  ok=len(rows)==8 and all(r['status']==0 and r['output']==expected and r['sha']==data['hashes']['ownleaf'] for r in rows)
  if ok:
   b=[r for r in rows if r['mode']=='B'];a=[r for r in rows if r['mode']=='A']
   drift={k:statistics.median(y[k]/x[k] for x,y in zip(a,b)) for k in ('user','cpu','wall')}
   count=sum(r['n'] for r in b);hits=sum(r['hits'] for r in b);idle=sum(r['idle'] for r in b)
   rate=count*5000/sum(r['user'] for r in b)
   capability=count>=180 and hits>=.95*count and idle<=1 and all(not r['bad'] and r['n'] for r in b) and .8<=rate<=1.2
   cost=all(.95<=x<=1.05 for x in drift.values())
   def load(x):
    return [int(x[k]) for k in ('cpu','cpu'+str(cpu))]+[int(re.search('^'+k+r' (\d+)',x['cg'],re.M)[1]) for k in ('nr_throttled','throttled_usec')]
   try:quiet=load(data['before'])==load(data['after'])
   except (KeyError,TypeError):quiet=None
   data.update(count=count,hits=hits,idle=idle,rate=rate,capability=capability,drift=drift,cost=cost,quiet=quiet,valid=bool(capability and cost and quiet))
  else:data.update(valid=False)
 finally:print(json.dumps(data,separators=(',',':')))
