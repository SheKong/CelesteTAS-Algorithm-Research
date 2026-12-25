"""Receding-horizon search. A projection orders proposals, never awards points."""
from itertools import islice
if __package__:
    from .motion import cadence, contacts, dash, edges, levers, nudge, retract, suture
else:
    from motion import cadence, contacts, dash, edges, levers, nudge, retract, suture

TICK = 170000


def gap(f, g):
    if f is None or f.x is None or g.x is None:
        return 1e6
    return (abs(f.x-g.x) + abs(f.y-g.y) + .035*(abs(f.vx-g.vx)+abs(f.vy-g.vy))
            + 5*(f.state!=g.state) + 5*(f.dashes!=g.dashes) + 1.5*(f.on_ground!=g.on_ground))


def fingerprint(f):
    return (f.x,f.y,f.vx,f.vy,f.state,f.dashes,f.on_ground)


class Wave:
    def __init__(self, s):
        self.s, self.root, self.r, self.start_gain = s,s.winner,s.record,s.best
        self.n = len(self.root)
        self.mother = self.root+s.tail
        self.fr = self.r.frames
        self.used = len(self.fr)
        self.ev = [(t-s.start.frame-s.a,e,d) for t,e,d in self.r.events
                   if e in ("room","entered","heart")]
        self.heart = next((i for i,e,d in self.ev if e=="heart"), None)
        self.end = min(self.n, self.heart or self.used)
        self.k = self.root[:self.end]
        self.gates = [(t,d) for t,e,d in self.ev if e=="room" and 1<t<=self.n+8]
        self.seen = set()
        self.exits = {}
        self.near = {}
        self.joined = set()
        self.windows = []
        left = 0
        for t,e,d in self.ev:
            if t>self.end:
                break
            if e=="entered":
                left = t
            if e=="room" and t>left:
                self.windows.append((left,t))
                left = t
        if left<self.end:
            self.windows.append((left,self.end))

    def tick(self, end):
        return self.r.times[end-1]//TICK if end else 0

    def clips(self, seq, look):
        # Trim the common suffix to a cheap checkpoint after the last edit.
        for z in seq:
            if not z or z==self.k:
                continue
            h = hash(z)
            if h in self.seen:
                continue
            self.seen.add(h)
            j = min(self.end,len(z))
            tail = 0
            while tail<j and self.k[-1-tail]==z[-1-tail]:
                tail += 1
            cut = max(1,self.end-tail)
            mark = min(self.used, cut+look)
            if self.gates and cut<=self.gates[0][0]<=mark+10:
                mark = min(self.used,max(mark,self.gates[0][0]+6))
            delta = len(z)-self.end
            plan = (z+self.mother[self.end:mark])[:mark+delta]
            if plan:
                yield z+self.root[self.end:], plan, mark, cut

    def snap(self, patch, plan, r, mark, stage):
        if not self.gates:
            return
        t,d = self.gates[0]
        if mark<t-8 or t<5:
            return
        event = next(((f-self.s.start.frame-self.s.a,n) for f,e,n in r.events if e=="room"),None)
        if not event or event[1]!=d:
            return
        b = event[0]
        # Splice at the *measured* room event. Do not swallow fixed exterior.
        h = b+min(0,self.n-t)
        if h<0 or b>len(plan) or (t>self.n and plan[h:b]!=self.mother[self.n:t]):
            return
        fixed = plan[:h]+self.root[t:]
        if fixed==patch or fixed==self.root or not fixed:
            return
        g = len(patch)-len(fixed)+(self.tick(mark)-r.time//TICK)
        if g<=self.s.best-self.start_gain:
            return
        sig = (b,plan[max(0,b-18):b],r.time,fingerprint(r.last))
        if sig not in self.exits:
            self.exits[sig] = fixed
            if len(self.exits)<=40:
                self.s.offer(fixed,stage+".sync",pad=True)

    def prescreen(self, data, stage, until, fast):
        s = self.s
        retry = []
        for (patch,plan,mark,cut),(_,r) in zip(data,s.batch((p for _,p,_,_ in data),stage,until,size=len(data))):
            if not r.time or r.time_reset or r.warnings or not r.last:
                continue
            if r.stop==s.m["terminal"][0]:
                if r.time < s.initial_time-s.best*TICK:
                    s.offer(patch,stage,pad=True)
                continue
            if r.stop!="done" or r.last.x is None:
                continue
            g = self.tick(mark)-r.time//TICK
            dist = gap(r.last,self.fr[mark-1])
            if self.gates:
                self.snap(patch,plan,r,mark,stage)
            if g<=s.best-self.start_gain:
                continue
            sign = (mark,g,fingerprint(r.last))
            if sign in self.joined:
                continue
            self.joined.add(sign)
            if dist<40 and len(self.near)<600:
                self.near[sign] = (dist-min(g,5)*.7,patch,cut,mark)
            if dist<.08 or dist<5 and self.used-mark<180:
                s.offer(patch,stage,pad=True)
            elif dist<27 or fast and dist<58:
                retry.append((dist,patch,mark,g))
        if retry:
            self.downstream(retry,stage,until)

    def downstream(self, retry, stage, until):
        s = self.s
        opts = []
        for dist,patch,mark,g in sorted(retry,key=lambda x:x[0]-x[3])[:22]:
            if g<=s.best-self.start_gain:
                continue
            delta = len(patch)-self.n
            end = min(self.used,mark+115)
            p = (patch+s.tail)[:end+delta]
            opts.append((patch,p,end))
        for (patch,p,end),(_,r) in zip(opts,s.batch((p for _,p,_ in opts),"follow",until)):
            if r.warnings or not r.time or r.time_reset:
                continue
            finish = r.stop==s.m["terminal"][0]
            if finish and r.time<s.initial_time-s.best*TICK:
                s.offer(patch,stage,pad=True)
            elif (r.stop=="done" and self.tick(end)-r.time//TICK>s.best-self.start_gain
                  and gap(r.last,self.fr[end-1])<20):
                sig = (end,r.time,fingerprint(r.last))
                if sig not in self.joined:
                    self.joined.add(sig)
                    s.offer(patch,stage,pad=True)

    def scan(self, seq, stage, until, look=62, fast=False, stop=True):
        it = self.clips(seq, look)
        s = self.s
        while s.elapsed()<until:
            data = list(islice(it,16 if fast else 56))
            if not data:
                break
            self.prescreen(data,stage,until,fast)
            if stop and s.best>self.start_gain:
                return

    def quick(self, until):
        s = self.s
        # Win first, then roll the edit coordinates forward on the winner.
        self.scan(retract(self.k), "short", until, 55, fast=True)
        if s.best==self.start_gain:
            self.scan(cadence(self.k,0),"pulse",until,58)


def solve(s):
    start = s.elapsed()
    def split(q):
        return start+q*(s.limit-start)
    from legacy import first, internal_routes
    from gatefront import gate
    from arcs import arcs
    from freeze import freeze
    w = Wave(s)
    first_gate = w.gates[0][0] if w.gates else None
    cross = first_gate is not None and any(first_gate<t<w.n-6 and e=="entered" for t,e,d in w.ev)
    near_exit = not cross and first_gate is not None and w.n-60<=first_gate<=w.n
    finish = w.heart and w.heart<=w.n
    if cross and (w.n>540 or w.ev[0][0]==1):
        internal_routes(w,split(.51))
        w = Wave(s)
        cross=False
    if near_exit:
        w.scan(islice(retract(w.k),len(edges(w.k))),"drop",split(.05),fast=True)
        w = Wave(s)
        gate(w,split(.18))
        w = Wave(s)
    elif not finish and w.n<1100 and s.elapsed()<split(.57 if cross else .23):
        first(w,split(.57 if cross else .23))
    elif finish:
        w.scan(islice(retract(w.k),len(edges(w.k))),"drop",split(.07),fast=True)
        w = Wave(s)
        freeze(w,split(.44))
    for _ in range(12):
        if s.elapsed()>=split(.26):
            break
        w = Wave(s)
        w.quick(split(.26))
        if s.best==w.start_gain:
            break
    w = Wave(s)
    if not near_exit and s.elapsed()<split(.38):
        w.scan(cadence(w.k,1),"hold",split(.38),look=52)
        w = Wave(s)
    if not finish:
        freeze(w,split(.37 if near_exit else .49))
        w = Wave(s)
    if s.elapsed()<split(.70):
        arcs(w,split(.70))
        w = Wave(s)
    for label,generate,deadline in (
        ("hold",lambda:cadence(w.k,1),.73),
        ("edge",lambda:levers(w.k),.76),
        ("touch",lambda:nudge(w.k,contacts(w.k,w.fr),w.fr),.83),
        ("axis",lambda:suture(w.k,w.fr),.89),
        ("triple",lambda:cadence(w.k,2),.95),
        ("axis2",lambda:suture(w.k,w.fr,True),1),
    ):
        if s.elapsed()>=split(deadline):
            continue
        w.scan(generate(),label,split(deadline),look=52)
        if s.best>w.start_gain:
            w = Wave(s)
            w.quick(split(deadline))
            if s.best>w.start_gain:
                w = Wave(s)
