"""Event-driven edits around launches, landings and rebounds, then learned weaving."""
from motion import steer, edges
from search import Wave, fingerprint
from loom import Screen
from weft import Policy, weave, valid
from optimize import Search, bridge, fall
from drift import flight
from loomrelay import launches, relay
from transit import boost, bypass
from extra import bounce, refine, takeoff
from rise import rise, sites
from trim import trim
from itertools import islice
from loomlift import motifs,lift
from recover import recover
from tandem import tandem


def kicks(w):
    k,f=w.k,w.fr
    dashes=[i for i in range(1,len(k)) if f[i].state=="Dash" and f[i-1].state!="Dash"]
    for a,b in zip(dashes,dashes[1:]):
        if not 10<=b-a<=44 or not valid(k,a,b):continue
        h=next((i for i in range(a+1,b) if f[i].state!="Dash"),b)
        if h>=b-3 or abs(f[h].vx)<225 or f[h].vy>=0:continue
        j=next((i for i in range(h+1,b) if f[i].vy<-80 and f[i].vy<f[i-1].vy-45),None)
        if j is None or not set(k[j])&set("JK"):continue
        d="R" if f[h].vx>0 else "L"
        p=a
        while p and a-p<8 and set(k[p-1])<=set("LRD"):p-=1
        # Correct the next jump-to-dash handoff when the new launch lands early or late.
        snaps=[i for i in dashes if b+5<i<b+48 and set(k[i-1])&set("JK")]
        ahead=snaps[:1] if snaps else []
        for pre in (p,a,h):
            path=k[:pre]+tuple(steer(x,d) for x in k[pre:j])
            for gain in (1,2,3):
                for shift in (0,1,2,-1,3,-2,4):
                    room=b-j-shift-gain-1
                    if j+shift<=h or room<0:continue
                    head=path[:j+shift]+(d,)*max(0,shift)+(k[j],)
                    for coast in (0,1,2,4,room):
                        if coast>room:continue
                        z=head+(d+"J",)*(room-coast)+(d,)*coast+k[b:]
                        yield z,("kick",gain,shift,coast,0)
                        for t in ahead:
                            if not valid(k,t-1,t+1):continue
                            i=t-gain
                            for pos in (i,i-2):
                                yield z[:pos]+(z[i-1],)+z[pos+1:],("kick",gain,shift,coast,pos-i+1)
                            yield z[:i-1]+(z[i],)+z[i:],("kick",gain,shift,coast,-2)


class Bridge:
    """Reuse the already-running solver and immutable prefix for Ember's request schema."""
    def __init__(self,s):
        self.s=s
        self.origin=s.start.frame+s.a
        self.tail,self.patch=s.tail,s.winner
        self.m,self.rng,self.offer=s.m,s.rng,s.offer
        self.record=self.decode(s.record)

    @property
    def best(self):
        return self.s.best

    @staticmethod
    def decode(r):
        return dict(frames=[(f.frame,*fingerprint(f)) for f in r.frames],times=r.times,
                    count=r.count or len(r.frames),events=r.events,stop=r.stop,time=r.time,detail=r.detail,
                    warnings=r.warnings,timeReset=r.time_reset)

    def batch(self,plans,label,gate=False):
        return [self.decode(r) for z,r in self.s.batch(plans,label,self.s.limit,size=60,gate=gate)]


def physical(s,by):
    w=Wave(s)
    if not 15<len(w.k)<=950:return
    check=Screen(w)
    check.search(boost(w),by(.025),"transit",12)
    if s.best>w.start_gain:return
    check.search(bypass(w),by(.108),"transit",20)
    if s.best>w.start_gain or not valid(w.k,0,len(w.k)):return
    b=Bridge(s)
    e=Search(b,s.elapsed,s.log)
    if next(sites(e),None):
        if refine(e,islice(takeoff(e),12),by(.12),"takeoff"):
            if rise(Search(Bridge(s),s.elapsed,s.log),by(.48)):
                trim(Search(Bridge(s),s.elapsed,s.log),by(.88))
            return
    rebound=any(g.vy<-130 and f.vy>=80 and g.state=="Normal"
                for f,g in zip(w.fr,w.fr[1:len(w.k)]))
    if rebound:
        # Let a rebound finish its feedback pass even with an expensive cold start.
        flight(e,by(.44))
        if s.best>e.base:
            child=Search(Bridge(s),s.elapsed,s.log)
            refine(child,bounce(child),by(.55))
            return
    e.sweep(bridge(e),"kick",by(.026))
    if s.best>e.base:return
    e.sweep(fall(e),"fall",by(.04))
    if s.best>e.base:return
    Screen(w).search(kicks(w),by(.13),"landing",32)


def solve(s):
    from search import solve as sprint
    start=s.elapsed()
    def by(q):
        return start+q*(s.limit-start)
    w=Wave(s)
    if any(e=="entered" and t<w.end for t,e,d in w.ev) and w.end==w.n:
        tandem(Search(Bridge(s),s.elapsed,s.log),by(.78))
        if s.best:w=Wave(s)
    if next(motifs(w),None):
        lift(w,by(.73))
    if w.gates and w.end==w.n and w.n<=w.gates[0][0]<=w.n+18 and next(launches(w),None):
        relay(w,by(.94),deep=True)
    if s.elapsed()<by(.13):
        physical(s,by)
    w=Wave(s)
    check=Screen(w)
    limit=s.elapsed()
    check.search(((w.k[:i]+w.k[i+1:],("delete",)) for i in reversed(edges(w.k))),
                 min(limit+.062*(s.limit-start),by(.20)),"control",16)
    check.search(weave(w.k,w.fr,Policy.load()),by(.52))
    s.log("woven",seen=len(check.seen),tried=len(check.ready),gain=s.best)
    if not s.best and s.elapsed()<by(.65):
        recover(s,by(.65))
    if s.elapsed()<by(.98):
        sprint(s)
