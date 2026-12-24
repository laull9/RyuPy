"""Linux-only unscored host screen. Fresh experiment, never rescore old data."""
import os, sys, re, time, json
from pathlib import Path

ROOT = Path('/sys/fs/cgroup')
INIT_NS = 'cgroup:[%d]' % 0xEFFFFFFB  # linux/uapi/linux/nsfs.h CGROUP_NS_INIT_INO

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def topology(ns, lines, groups):
    require(ns == INIT_NS, 'not initial cgroup namespace: ' + str(ns))
    rows = [s.split() for s in lines]
    mounts = [r for r in rows if r[r.index('-')+1] == 'cgroup2']
    require(len(mounts) == 1, 'cgroup2 mount missing or ambiguous')
    m = mounts[0]
    require(m[3:5] == ['/', str(ROOT)], 'hidden cgroup2 root: '+str(m[3:5]))
    require(not any(r is not m and (r[4] == str(ROOT) or r[4].startswith(str(ROOT)+'/')) for r in rows),
            'overlay under '+str(ROOT))
    require(len(groups) == 1 and groups[0].startswith('0::/'), 'not unified cgroup v2')
    rel = groups[0][3:]
    require('/' + '/'.join(Path(rel).parts[1:]) == rel and '..' not in Path(rel).parts, 'bad cgroup: '+rel)
    return dict(namespace=ns, mount=m, cgroup=rel)

def read_topology():
    return topology(os.readlink('/proc/self/ns/cgroup'), Path('/proc/self/mountinfo').read_text().splitlines(),
                    Path('/proc/self/cgroup').read_text().splitlines())

def chain(rel):
    cur = ROOT
    yield cur
    for part in Path(rel).parts[1:]:
        cur = cur / part
        yield cur

def snapshot(core):
    s = read_topology()
    s['pin'] = sorted(os.sched_getaffinity(0))
    s['steal'] = {v[0]:int(v[8]) for v in map(str.split, Path('/proc/stat').read_text().splitlines())
                  if v and v[0] in ('cpu','cpu'+str(core))}
    s['quota'] = {}
    for path in chain(s['cgroup']):
        st = path.stat()
        require(path.resolve(strict=True) == path and st.st_dev == ROOT.stat().st_dev, 'mount mismatch: '+str(path))
        files = {p.name for p in path.iterdir()}
        entry = {'inode':st.st_ino}
        for name in ('cpu.max','cpu.max.burst','cpu.stat','cpuset.cpus.effective','cgroup.controllers','cgroup.subtree_control','cgroup.type'):
            if name in files:
                entry[name] = (path/name).read_text().strip()
        s['quota'][str(path)] = entry
    require(read_topology() == {k:s[k] for k in ('namespace','mount','cgroup')}, 'migration during snapshot')
    return s

def noise(s, core):
    require(s['pin'] == [core], 'unexpected affinity')
    require(set(s['steal']) == {'cpu', 'cpu'+str(core)} and all(type(v) is int and v>=0 for v in s['steal'].values()), 'missing/invalid steal')
    require(topology(s['namespace'], [' '.join(s['mount'])], ['0::'+s['cgroup']])['mount']==s['mount'], 'unverified topology')
    key = {k:s[k] for k in ('namespace','mount','cgroup','pin','steal')}
    require(set(s['quota'])==set(map(str,chain(s['cgroup']))), 'incomplete ancestry')
    parent = None
    for path in chain(s['cgroup']):
        p = str(path)
        d = s['quota'][p]
        for field in ('inode','cpu.stat','cgroup.controllers','cgroup.subtree_control'):
            require(field in d, p+': missing '+field)
        ctrl = set(d['cgroup.controllers'].split())
        enabled = set(d['cgroup.subtree_control'].split())
        require(enabled <= ctrl, p+': invalid subtree controllers')
        if path == ROOT:
            require('cpu' in ctrl and 'cgroup.type' not in d, p+': unsupported root/controller')
        else:
            require(d.get('cgroup.type') == 'domain' and ('cpu' in ctrl)==('cpu' in parent), p+': ambiguous controller')
        active = path != ROOT and 'cpu' in parent
        if active:
            require(re.fullmatch(r'(max|[1-9]\d*) [1-9]\d*', d.get('cpu.max','')), p+': invalid cpu.max')
        else:
            require('cpu.max' not in d and 'cpu.max.burst' not in d, p+': unexpected quota')
        if 'cpu.max.burst' in d:
            require(d['cpu.max.burst'].isdigit(),p+': invalid burst')
        if path != ROOT and 'cpuset' in parent:
            require(bool(d.get('cpuset.cpus.effective')), p+': missing cpuset')
        if 'cpuset.cpus.effective' in d:
            mask = d['cpuset.cpus.effective']
            require(re.fullmatch(r'\d+(-\d+)?(,\d+(-\d+)?)*', mask), p+': bad cpuset')
            ranges = [(int(x.split('-')[0]),int(x.split('-')[-1])) for x in mask.split(',')]
            require(all(l<=h for l,h in ranges) and any(l<=core<=h for l,h in ranges), p+': pinned core unavailable')
        stats = {}
        for line in d['cpu.stat'].splitlines():
            pair = line.split()
            require(len(pair)==2 and pair[1].isdigit() and pair[0] not in stats, p+': malformed cpu.stat')
            stats[pair[0]] = int(pair[1])
        require({'usage_usec','user_usec','system_usec'} <= stats.keys(), p+': incomplete cpu.stat')
        counters = {'nr_throttled','throttled_usec','nr_periods'}
        if active or counters & stats.keys():
            require(counters<=stats.keys(), p+': incomplete throttle counters')
        for name in ('nr_throttled','throttled_usec'):
            key[p+':'+name] = stats.get(name)
        for name in ('inode','cpu.max','cpu.max.burst','cpuset.cpus.effective','cgroup.controllers','cgroup.subtree_control','cgroup.type'):
            key[p+':'+name] = d.get(name)
        parent = enabled
    return key

def check(points,core):
    require(len(points)>=2, 'need two snapshots')
    base = noise(points[0],core)
    for idx, point in enumerate(points[1:],1):
        now = noise(point,core)
        for key in base:
            require(key in now and now[key]==base[key], f'point {idx}: changed {key}')

def clean(points,core):
    try:
        check(points,core)
    except (KeyError,TypeError,ValueError,IndexError,AttributeError) as e:
        print('host refused:', e, file=sys.stderr)
        return False
    return True

def pilot(blocks):
    """Three fresh unscored counterbalanced 0/N/2N/3N groups, per workload."""
    require(len(blocks)==3,'expected three pilot groups')
    for a in 'CRcr':
        for row in blocks:
            require(set(row)=={0,1,2,3} and all(set(cell)==set('CRcr') for cell in row.values()), 'pilot labels/doses')
            u=[row[n][a]['user_us'] for n in range(4)]
            require(all(type(x) is int and 20000<=x<=15000000 for x in u), a+': unscorable user duration')
            require(min(u[2]-u[1],u[3]-u[2])>=500000, a+': short adjacent user increments')
    return 'pilot only: eligible to freeze prospectively'

if __name__=='__main__':
    try:
        core=min(os.sched_getaffinity(0))
        os.sched_setaffinity(0,{core})
        a=snapshot(core)
        time.sleep(.25)
        b=snapshot(core)
        print(json.dumps([a,b]))
        check([a,b],core)
    except (OSError,KeyError,TypeError,ValueError,IndexError,AttributeError) as e:
        print('preflight refused:',e,file=sys.stderr)
        sys.exit(75)
