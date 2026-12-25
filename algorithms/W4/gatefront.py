"""Maximize signed progress one tick before a transition. Keep speed as a
second objective, then splice at the observed exit and test the real suffix.
"""
from motion import edges, steer, horiz, contacts
from search import fingerprint, gap, TICK


def departures(k, focus, quick):
    n = len(k)
    for i in focus:
        if i<0 or i>=n:
            continue
        for shift in (1,-1,2,-2) if quick else (3,-3,4,-4,5,-5):
            j = i+shift
            if j<0 or j>=n or i==0:
                continue
            a,b = min(i,j),max(i,j)
            yield k[:a]+(k[i-1] if shift>0 else k[i],)*(b-a)+k[b:]
        if quick:
            yield k[:i]+k[i+1:]
            yield k[:i]+(k[i],)+k[i:]
        for j in (i-1,i) if quick else (i-3,i-2,i+1,i+2):
            if j<0 or j>=n:
                continue
            key = k[j]
            d = horiz(key)
            jump = "K" if j and "J" in k[j-1] else "J"
            for side in ("","L","R"):
                if side!=d:
                    yield k[:j]+(steer(key,side),)+k[j+1:]
                if not quick:
                    yield k[:j]+(side+jump+"G",)+k[j+1:]
                    yield k[:j]+(side+jump,)+k[j+1:]
            if quick:
                for v in (d+jump,d+jump+"G",d):
                    yield k[:j]+(v,)+k[j+1:]
            else:
                for side in ("","L","R"):
                    for count in (2,4):
                        yield k[:j]+tuple(steer(u,side) for u in k[j:j+count])+k[j+count:]


class Front:
    def __init__(self,w,until):
        self.w, self.s, self.until = w,w.s,until
        self.t,self.dest = w.gates[0]
        self.k = w.mother[:self.t]
        self.goal = w.fr[self.t-1]
        a = w.fr[max(0,self.t-8)]
        dx,dy = self.goal.x-a.x,self.goal.y-a.y
        if abs(dx)>abs(dy):
            self.x,self.y = (1 if dx>=0 else -1),0
        else:
            self.x,self.y = 0,(1 if dy>=0 else -1)
        self.focus = [i for i in reversed(edges(self.k)) if i<min(w.n,self.t) and i>=self.t-146]
        self.touch = [i for i in contacts(self.k,w.fr) if self.t-145<=i<w.n]
        self.tried,self.used = set(), set()
        self.pool,self.gates = {},{}
        self.scores = []
        self.saved = 0

    def canonical(self,seq):
        w = self.w
        for p in seq:
            if not p:
                continue
            cut = min(w.n,self.t)
            q = (p+(self.k[-1],)*3)[:self.t-1]
            if self.t>w.n:
                q = q[:max(0,cut-1)]+w.s.tail[:self.t-cut]
            if len(q)!=self.t-1:
                continue
            sig = hash(q)
            if sig not in self.tried:
                self.tried.add(sig)
                yield q

    def collect(self,seq,name):
        s,w = self.s,self.w
        if s.elapsed()>=self.until:
            return
        to_replay = []
        for p,r in s.batch(self.canonical(seq),"exit."+name,self.until,gate=True):
            if r.stop not in ("room","done") or r.warnings or not r.last or r.last.x is None:
                continue
            f = r.last
            sign = (fingerprint(f),r.time,r.stop)
            if sign in self.used:
                continue
            self.used.add(sign)
            gain = w.tick(self.t)-r.time//TICK
            if r.stop=="room":
                if r.detail!=self.dest or gain<=0:
                    continue
                b = r.count
                clip = min(0,w.n-self.t)
                if b+clip<1 or clip and p[b+clip:b]!=s.tail[:-clip]:
                    continue
                patch = p[:b+clip]+w.root[self.t:]
                self.gates[sign] = (gain,patch)
                to_replay.append((gain,patch))
                if len(to_replay)>=12:
                    self.cross(to_replay)
                    to_replay.clear()
                    if s.best>w.start_gain:
                        return
                continue
            a = self.goal
            dx,dy = f.x-a.x,f.y-a.y
            behind = -self.x*dx-self.y*dy
            sideways = abs(self.y*dx-self.x*dy)
            if behind>32 or sideways>35:
                continue
            # Distinct bins protect a slower entry with useful stored speed.
            score = behind+.11*sideways+.004*(abs(f.vx-a.vx)+abs(f.vy-a.vy))-.55*gain
            key = (round(behind*4),round(sideways),round(f.vx/20),round(f.vy/20),f.state)
            if key not in self.pool or score<self.pool[key][0]:
                self.pool[key]=(score,p+(self.k[-1],),behind,sideways)
        self.cross(to_replay)

    def cross(self,opts):
        if not opts:
            return
        w,s = self.w,self.s
        end = min(w.used,self.t+90)
        tests = [(patch,(patch+s.tail)[:end+len(patch)-w.n]) for _,patch in opts]
        order = []
        for (patch,plan),(_,r) in zip(tests,s.batch((p for _,p in tests),"handoff",self.until)):
            if r.stop=="done" and gap(r.last,w.fr[end-1])<38:
                order.append((gap(r.last,w.fr[end-1]),patch))
            elif r.stop==s.m["terminal"][0]:
                order.append((0,patch))
        for _,p in sorted(order)[:6]:
            if s.elapsed()<self.until and s.offer(p,"exit."+str(self.t),pad=True):
                return

    def pairs(self):
        # Carry the adjusted last jump/release while optimizing the previous
        # contact. Ties in the projection do not imply identical button states.
        top = [r[1] for r in sorted(self.pool.values())[:12]]
        if not top:
            return
        for i in self.focus:
            for k in top[:4]:
                yield from departures(k,[i],True)
        for k in top:
            for i in self.touch:
                yield from departures(k,[i],False)

    def run(self):
        w,s = self.w,self.s
        a,b = self.t,self.t-1
        self.collect(departures(self.k,self.focus,True),"solo")
        if s.best==w.start_gain:
            self.collect(self.pairs(),"pairs")
        if s.best==w.start_gain:
            self.collect(departures(self.k,self.focus,False),"wide")
        head = sorted(self.pool.values())[:4]
        s.log("front", target=a, probe=b, unique=len(self.used), exits=len(self.gates),
              best=[(round(x,3),round(y,3)) for v,k,x,y in head],gain=s.best)


def gate(w,until):
    if not w.gates or w.gates[0][0]<12 or w.s.elapsed()>=until:
        return
    t,_ = w.gates[0]
    if t>w.used or t+95<w.n or w.fr[t-1].x is None or w.fr[t-8].x is None:
        return
    Front(w,until).run()
