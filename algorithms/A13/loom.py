"""Checkpoint and suffix adapter for the compact transducer."""
from itertools import islice

if __package__:
    from .motion import edges
    from .search import Wave, gap, fingerprint, TICK
    from .weft import Policy, weave
    from .flight import airborne, test_gate
    from .loomrelay import launches, relay
    from .loomlift import lift, motifs
else:
    from motion import edges
    from search import Wave, gap, fingerprint, TICK
    from weft import Policy, weave
    from flight import airborne, test_gate
    from loomrelay import launches, relay
    from loomlift import lift, motifs


class Screen:
    def __init__(self,w):
        self.w=w
        self.s=w.s
        self.tape=w.k
        self.seen=set()
        self.latch=set()
        self.ready={}

    def clips(self,pairs):
        w=self.w
        n=len(self.tape)
        for z,p in pairs:
            if not z or z==self.tape:
                continue
            h=hash(z)
            if h in self.seen:
                continue
            self.seen.add(h)
            tail=0
            while tail<min(n,len(z)) and self.tape[n-1-tail]==z[len(z)-1-tail]:
                tail+=1
            cut=n-tail
            end=min(w.used,cut+34)
            if w.heart and end>=w.heart:
                end=min(w.used,w.heart+1)
            plan=(z+w.mother[n:end])[:end+len(z)-n]
            if plan:
                yield z,p,cut,end,plan

    def offer(self,z,p,tag):
        w=self.w
        if self.s.offer(z+w.root[w.end:],tag+"."+p[0],pad=True):
            self.s.log("elite",program=p,delta=self.s.best-w.start_gain,q=self.s.queries)
            return True
        return False

    def batch(self,items,until,tag):
        w,s=self.w,self.s
        t0=s.best
        follow={}
        for (z,p,cut,end,plan),(_,r) in zip(items,s.batch((v[-1] for v in items),tag,until,size=len(items))):
            if r.time is None or r.time_reset or r.warnings or not r.last:
                continue
            if r.stop==s.m["terminal"][0] and r.time<s.initial_time-s.best*TICK:
                self.offer(z,p,tag)
                continue
            if r.stop!="done" or r.last.x is None:
                continue
            lead=w.tick(end)-r.time//TICK
            if lead<=s.best-w.start_gain:
                continue
            dist=gap(r.last,w.fr[end-1])
            sig=(end,lead,fingerprint(r.last))
            if sig in self.latch:
                continue
            self.latch.add(sig)
            if dist<.01:
                self.offer(z,p,tag)
            elif dist<46 or (w.heart and end>=w.heart):
                follow[sig]=(dist,lead,z,p,cut,end)
        tests=[]
        for dist,lead,z,p,cut,end in sorted(follow.values(),key=lambda v:v[0]-v[1])[:12]:
            if lead<=s.best-w.start_gain:
                continue
            mark=min(end+98,w.used)
            for t,e,d in w.ev:
                if e=="entered" and end<t<=mark+16:
                    mark=min(t+21,w.used)
                    break
            n=len(self.tape)
            path=(z+w.mother[n:mark])[:mark+len(z)-n]
            tests.append((z,p,mark,path))
        for (z,p,mark,path),(_,r) in zip(tests,s.batch((t[-1] for t in tests),tag+".follow",until)):
            if r.time is None or r.time_reset or r.warnings or not r.last:
                continue
            if r.stop==s.m["terminal"][0]:
                if r.time<s.initial_time-s.best*TICK:
                    self.offer(z,p,tag)
            elif r.stop=="done" and w.tick(mark)-r.time//TICK>s.best-w.start_gain:
                dist=gap(r.last,w.fr[mark-1])
                sig=(mark,r.time,fingerprint(r.last))
                if dist<18 and sig not in self.ready:
                    self.ready[sig]=p
                    self.offer(z,p,tag)
        return s.best>t0

    def search(self,seq,until,tag="weft",width=20):
        it=self.clips(seq)
        while self.s.elapsed()<until:
            batch=list(islice(it,width))
            if not batch:
                break
            self.batch(batch,until,tag)


def loom(w,until,policy=None):
    policy=policy or Policy.load()
    check=Screen(w)
    check.search(weave(w.k,w.fr,policy),until)
    return check


def feedback(w,until):
    """Optional closed-loop stage. Supply an S3-compatible Wave and deadline."""
    if next(motifs(w),None) is not None:
        lift(w,until)
    if not w.gates or not w.n<=w.gates[0][0]<=w.n+18 or w.end!=w.n:
        return
    if next(launches(w),None) is not None:
        relay(w,until,deep=True)
    if w.s.elapsed()<until and w.s.best==w.start_gain:
        test_gate(w,airborne(w),until,"air")


def solve(s):
    from search import solve as sprint
    w=Wave(s)
    start=s.elapsed()
    def stage(q):
        return start+q*(s.limit-start)
    # Try controllers needing a particular type of contact immediately.
    # All proposals remain anchored to the same unchanged mother.
    gate=w.gates and w.n<=w.gates[0][0]<=w.n+18
    strong=gate and next(launches(w),None) is not None
    if strong:
        relay(w,stage(.80),deep=True)
    elif next(motifs(w),None) is not None:
        lift(w,stage(.54))
    check=Screen(w)
    if not s.best:
        check.search(((w.k[:i]+w.k[i+1:],("delete",)) for i in reversed(edges(w.k))),
                     max(stage(.065),min(s.elapsed()+.55,stage(.86))),"control",16)
    pol=Policy.load()
    if not s.best and gate and not strong:
        test_gate(w,airborne(w),stage(.24),"air")
    check.search(weave(w.k,w.fr,pol),stage(.56))
    s.log("woven",seen=len(check.seen),tried=len(check.ready),gain=s.best)
    if s.elapsed()<stage(.98):
        sprint(s)
