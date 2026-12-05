"""Frame-36 dry curtain only. Admit the scene and the non-depletion regime externally."""
from importlib import util
from pathlib import Path
from time import perf_counter_ns as clock

import numpy as np

TASKS = Path(__file__).resolve().parent.parent
spec = util.spec_from_file_location("debits", TASKS/"t163-device-fuel-conversion"/"recover.py")
debits = util.module_from_spec(spec)
spec.loader.exec_module(debits)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def qualify(initial, terminal, dt):
    require(initial.shape == terminal.shape[:-1] and terminal.shape[-1] == 4
            and initial.dtype == terminal.dtype == np.float16, "Expected initial fuel and native RGBA")
    require(dt.dtype == np.float32 and dt.shape == (112,)
            and np.all((dt > 0) & (dt <= np.float32(1/24))), "Unexpected schedule")
    lower = .75
    for step in dt:
        lower = float(np.nextafter(lower - float(np.float32(.2))*float(step) - 2**-10 - 2**-20, -np.inf))
    require(lower >= .34 and np.isfinite(initial).all() and np.isfinite(terminal).all(), "Unknown range")
    b = terminal.reshape(-1,4)
    eligible = b[:,2] > .5
    a = initial.ravel()
    require(np.all((a[eligible] >= .75) & (a[eligible] <= 1.25))
            and np.all(b[eligible,0].astype(float) >= lower)
            and np.all(b[:,0] <= a) and not b[:,3].any(), "Unsupported material")
    x,y = a.view("<u2"), b[:,0].view("<u2")
    changed = np.flatnonzero(x != y)
    require(np.all(eligible[changed] & (b[changed,1] >= 1)), "Unsupported debit")
    distinct, member = np.unique((x[changed].astype("<u4") << 16) | y[changed], return_inverse=True)
    start = (distinct >> 16).astype("<u2")
    end = (distinct & 65535).astype("<u2")
    steps, schedule = np.unique(dt, return_inverse=True)
    require(len(steps) == 5, "Wrong dt values")
    # 13681 and 15616 are the extremal positive half words admitted in T166.
    domain = np.arange(13681,15617,dtype="<u2")
    one = []
    for step in steps:
        dest, ambiguous = debits.debit(domain, np.float32(.1), step, "rtz")
        require(not ambiguous.any() and np.all(dest[1:] > dest[:-1]) and np.all(dest < domain),
                "Ambiguous, unordered or nondecreasing source update")
        one.append(dest)
    return changed, member, start, end, domain, one, schedule


def inverse(domain, one):
    rows = []
    for dest in one:
        low = int(dest[0])
        row = np.full(int(dest[-1])-low+1,65535,dtype="<u2")
        row[dest-low] = domain
        rows.append((low,row))
    return rows


def backward(rows, schedule, start, end):
    active = np.arange(len(start))
    current = end
    first = np.empty(len(start),dtype="<u2")
    for j in reversed(range(len(schedule))):
        if not active.size:
            break
        low, row = rows[schedule[j]]
        # Unsigned wrap below low or an index above the last word raises IndexError.
        previous = row[current-low]
        origin = start[active]
        require(not (previous > origin).any(), "Skipped initial value or missing inverse")
        more = previous != origin
        first[active[~more]] = j
        active = active[more]
        current = previous[more]
    require(not active.size, "Insufficient steps")
    return first


def suffix(domain, one, schedule):
    k = len(schedule)
    # Index 0 is an absorbing invalid entry. The admitted starts never hit it.
    table = np.zeros((k+1,len(domain)+1),dtype="<u2")
    table[k,1:] = domain
    offsets = [np.maximum(a.astype(np.intp)-int(domain[0])+1,0) for a in one]
    for j in reversed(range(k)):
        table[j,1:] = table[j+1,offsets[schedule[j]]]
    return table, sum(a.nbytes for a in offsets)


def forward(table, column, end, route):
    if route == "F":
        equal = table[:,column] == end
        require(np.all(np.count_nonzero(equal,axis=0)==1), "Missing or nonunique suffix")
        return np.argmax(equal,axis=0)
    lo = np.zeros(len(end),dtype=np.intp)
    hi = np.full_like(lo,len(table)-1)
    # K itself is a valid upper bound because the admitted endpoint is below its start.
    for _ in range((len(table)-1).bit_length()):
        mid = (lo+hi)//2
        below = table[mid,column] < end
        lo = np.where(below,mid+1,lo)
        hi = np.where(below,hi,mid)
    require(np.all(lo==hi) and np.all(table[lo,column]==end), "Missing suffix")
    return lo


def infer(initial_fuel, terminal_atlas, dt, route):
    t0 = clock()
    require(route in ("B","F","I"),"Unknown route")
    changed, member, start, end, domain, one, schedule = qualify(initial_fuel,terminal_atlas,dt)
    t1 = clock()
    if route == "I":
        tables = inverse(domain,one)
        t2 = clock()
        first = backward(tables,schedule,start,end)
        payload, scratch = sum(row.nbytes for _,row in tables), 0
    else:
        table, scratch = suffix(domain,one,schedule)
        t2 = clock()
        first = forward(table,start.astype(np.intp)-int(domain[0])+1,end,route)
        payload = table.nbytes
    t3 = clock()
    events = np.empty(len(changed),dtype=debits.EVENT)
    events["texel"],events["first"],events["fuel"] = changed,first[member],start[member]
    events.sort(order=["first","texel"])
    t4 = clock()
    return events, dict(qualify_ns=t1-t0,table_ns=t2-t1,query_ns=t3-t2,pack_ns=t4-t3,
                        source_table_bytes=sum(a.nbytes for a in one),route_table_bytes=payload,
                        build_index_bytes=scratch,events_bytes=events.nbytes,groups=len(start))


def material(terminal_atlas, events, dt, duration):
    require(duration in (5.,7.5), "Unqualified target")
    result, ambiguous = debits.materialize(terminal_atlas,events,dt,len(dt),np.float32(1/duration),"rtz")
    require(ambiguous == 0,"Ambiguous target")
    return result
