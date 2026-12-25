"""Small adapter for the unmodified Cup 01 moves.py and variants.py."""
from dataclasses import replace
from itertools import islice

import moves
import variants
from search import gap


class Legacy:
    def __init__(self, w, until, offset=0, end=None):
        self.w = w
        self.s = s = w.s
        self.until = until
        self.origin = s.start.frame
        self.prefix = w.root[:offset]
        self.after = w.root[end:] if end is not None else ()
        self.a = s.a+offset
        self.base = s.base
        self.frames = w.fr[offset:]
        self.k = w.root[offset:end]
        self.used = w.used-offset
        self.suffix = self.after+s.tail
        self.ablate = None
        self.log = s.log
        self.rng = s.rng

    @property
    def best(self):
        return self.s.best-self.w.start_gain

    def batch(self, seq, tag, size=48, rows="last", room=False):
        if not self.prefix:
            for p,r in self.s.batch(seq,"R."+tag,self.until,size=size,rows=rows,gate=room):
                if r.last and r.last.x is not None:
                    yield p,r
            return
        off=len(self.prefix)
        # A room-limited call from a wide window must ignore exits before
        # this leg. Keep the real transition and trim the returned rows.
        limit=off+rows if isinstance(rows,int) else off if room else rows
        for path,r in self.s.batch((self.prefix+p for p in seq),"R."+tag,self.until,size=size,rows=limit):
            p=path[off:]
            if room:
                hit=next(((t,d) for t,e,d in r.events if e=="room" and t>self.origin+self.a),None)
                if hit:
                    t,d=hit
                    sub=[f for f in r.frames if f.frame<=t]
                    if not sub or sub[-1].frame!=t:
                        continue
                    r=replace(r,frames=sub,count=t-self.origin-self.a,stop="room",detail=d,
                              time=r.times[len(sub)-1]-self.w.tick(off)*170000)
            if r.last and r.last.x is not None:
                yield p,r

    def accept(self, patch, tag):
        if self.s.elapsed()<self.until:
            return self.s.offer(self.prefix+patch+self.after, "R."+tag, pad=True)
        return False

    def screen(self, seq, tag, look=64):
        n = len(self.k)
        h = max(0, min(self.used-n, look, len(self.suffix)))
        goal = self.frames[n+h-1]
        good = {}
        for p,r in self.batch((v+self.suffix[:h] for v in seq),tag):
            if not r.time or r.warnings or r.time_reset or r.stop not in ("done",self.s.m["terminal"][0]):
                continue
            patch = p[:-h] if h else p
            if r.stop!="done":
                if r.time<self.s.initial_time-self.s.best*170000 and self.accept(patch,tag):
                    return
                continue
            if self.w.tick(len(self.prefix)+n+h)-r.time//170000<=self.best:
                continue
            d = gap(r.last,goal)
            if d<.5 and self.accept(patch,tag):
                return
            if d<25:
                good.setdefault((d,r.time,r.last.x,r.last.y,r.last.vx,r.last.vy),patch)
        for sig in sorted(good)[:12]:
            if self.accept(good[sig],tag):
                return

    def routes(self):
        for t,d in self.w.gates[:1]:
            if any(q<t and e=="room" for q,e,n in self.w.ev):
                return
            c = next((q for q,e,n in self.w.ev if e=="entered" and n==d and q>t), self.w.n)
            if c+6>=self.w.n or t<10:
                continue
            left = max([q for q,e,n in self.w.ev if e=="entered" and q<t] or [0])
            if (self.frames[t-1].vy or 0)<-50:
                moves.relay_up(self,left,t,c)
            if not self.best:
                moves.ricochet(self,left,t,c)

    def helpers(self):
        if not self.k or self.used<self.w.n or not self.frames:
            return
        if 2<=self.w.n<=30:
            if self.frames[0].vx==0:
                self.screen(moves.drift(self),"drift",32)
            if not self.best:
                self.screen(moves.small(self),"small",92)
        if not self.best:
            self.w.scan(variants.extra(self),"R.shape",self.until,look=72,fast=True)


def first(w, until):
    old = Legacy(w,until)
    if w.gates and len(w.k)<1100:
        old.routes()
    if old.best:
        return
    w.scan(islice(moves.chords(w.k), len(moves.bounds(w.k))),"drop",until,look=64,fast=True)
    if old.best:
        return
    old.helpers()
    if old.best:
        return
    w.scan(moves.chords(w.k),"R.chords",until,look=62)
    if not old.best:
        w.scan(moves.mutations(w.k,w.s.rng),"R.shift",until,look=60)


def internal_routes(w,until):
    for t,d in w.gates:
        if w.s.elapsed()>=until:
            return
        c=next((q for q,e,n in w.ev if e=="entered" and n==d and q>t),w.n)
        if c+6>=w.n:
            continue
        a=max([q for q,e,n in w.ev if e=="entered" and q<t] or [0])
        hd=[a+i for i in moves.bounds(w.root[a:t]) if moves.dash(w.root[a+i]) and
            moves.side(w.root[a+i]) and not set(w.root[a+i])&set("UD")]
        if len(hd)<2 or not 29<=hd[-1]-hd[-2]<=95:
            continue
        if not any(f.vy==-140 and abs(f.vx or 0)>100 for f in w.fr[hd[-1]:t]):
            continue
        end=next((q for q in range(c,w.n) if moves.dash(w.root[q])),w.n)
        if not 8<=end-c<=48:
            continue
        offset=max(a,hd[-2]-12)
        old=Legacy(w,until,offset,end)
        moves.ricochet(old,0,t-offset,c-offset)
        if old.best:
            return
