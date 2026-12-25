"""Event-relative motion grammars: retime a contact and re-align later actions."""
from collections import Counter
from itertools import groupby, islice

TICK=170000


def change(k,track,ch):
    return "".join(x for x in "LRUDJKXCZVGSON" if x in ch or x in k and x not in track)


def runs(k,a,b):
    for key,it in groupby(k[a:b]):
        end=a+sum(1 for _ in it)
        yield a,end,key
        a=end


def controls(k,a,b):
    return 0<=a<b<=len(k) and not any(set(x)&set("SON") for x in k[a:b])


def err(f,g):
    if not f or f.x is None or g.x is None:return 1e6
    return (abs(f.x-g.x)+abs(f.y-g.y)+.035*(abs(f.vx-g.vx)+abs(f.vy-g.vy))
            +6*(f.dashes!=g.dashes)+7*(f.state!=g.state)+2*(f.on_ground!=g.on_ground))


class Events:
    def __init__(self,s):
        self.s=s
        self.k=s.initial
        self.f=s.record.frames
        self.end=len(self.k)
        self.body=self.k+s.tail
        self.dash=[i for i,f in enumerate(self.f[:self.end]) if i and f.state=="Dash" and self.f[i-1].state!="Dash"]
        self.seen=set()
        self.phases=Counter()
        self.tried=set()

    def variants(self,seq):
        for k,mark in seq:
            if k==self.k or not k or k in self.seen:continue
            self.seen.add(k)
            d=self.end-len(k)
            pos=min(len(self.f),mark)
            if pos-d>0:
                yield k,pos,(k+self.s.tail[:max(0,pos-self.end)])[:pos-d]

    def search(self,seq,stage,until):
        s=self.s
        it=self.variants(seq)
        while s.elapsed()<until:
            batch=list(islice(it,28))
            if not batch:break
            onward=[]
            for (k,i,plan),(_,r) in zip(batch,s.batch((v[-1] for v in batch),stage,until,size=28)):
                if not r.time or r.time_reset or r.warnings:continue
                if r.stop==s.m["terminal"][0] and r.time<s.initial_time:
                    if s.offer(k,stage):return True
                if r.stop!="done":
                    self.phases[stage+"."+r.stop]+=1
                    continue
                g=(s.record.times[i-1]-r.time)//TICK
                dist=err(r.last,self.f[i-1])
                if dist>54:continue
                self.phases[stage+".near"]+=1
                m=min(i+76,len(self.f))
                z=(k+s.tail[:max(0,m-self.end)])[:m-self.end+len(k)]
                onward.append((dist-1.3*g,k,m,z))
            group=sorted(onward)[:10]
            for (_,k,i,z),(_,r) in zip(group,s.batch((v[-1] for v in group),stage+".extend",until)):
                if not r.time or r.time_reset or r.warnings:continue
                if r.stop!=s.m["terminal"][0] and (r.stop!="done" or err(r.last,self.f[i-1])>19):continue
                if r.time>=s.record.times[i-1]:continue
                self.phases[stage+".tail"]+=1
                if s.offer(k,stage):return True
        return False

    def fall(self):
        k,f=self.k,self.f
        for d in self.dash:
            if d<8 or f[d-1].vy<125 or not set("LR")&set(k[d]):continue
            if not any("D" in x for x in k[max(0,d-23):d]):continue
            a=d-1
            while a>0 and d-a<45 and f[a-1].vy>-45 and f[a-1].state=="Normal":a-=1
            if d-a<9 or not controls(k,a,d+1):continue
            direction="L" if "L" in k[d] else "R"
            other="R" if direction=="L" else "L"
            down=next((j for j in range(a,d) if "D" in k[j]),a)
            start=max(a,down-10)
            trigger=next((j for j in range(start,d) if f[j].vy>=145),down)
            # Keep the original input at dash activation, or insert one more
            # dash update while taking two inputs out of the fall.
            for gain in (1,2):
                for shift in (gain,gain+1,gain+2):
                    h=d-shift
                    if h<=start:continue
                    for lift in (0,1,2,3,4,5):
                        for brake in (down,trigger,start,down+4,down-2):
                            if not start<=brake<h:continue
                            for early in ((),(other,), (other+"J",),("J",), (other,other),("",)):
                                for top in ("hold","clear"):
                                    z=list(k[:h])
                                    if top=="clear":
                                        for i in range(start,brake):z[i]=""
                                    for i in range(brake,h):
                                        z[i]=direction+("D" if i<h-lift else "")
                                    if early and start<brake:z[start:min(brake,start+len(early))]=early[:brake-start]
                                    for press in (direction,other,other+"G",""):
                                        z[-1]=press+("D" if not lift else "")
                                        dash=k[d:d+1]*(shift-gain)
                                        yield tuple(z)+dash+k[d:],d+14

    def dream(self):
        k,f=self.k,self.f
        sites=[]
        for d in self.dash:
            e=next((i for i in range(d+2,min(d+17,self.end)) if f[i].state=="DreamDash"),None)
            if e is None:continue
            b=next((i for i in range(e+1,self.end) if f[i].state!="DreamDash"),None)
            if b is not None and controls(k,d,b):sites.append((d,b))
        for d,b in sorted(sites,key=lambda p:("U" not in k[p[0]],"R" not in k[p[0]] and "L" not in k[p[0]])):
            h=next((i for i in self.dash if i>=b),min(b+64,self.end))
            if h-b<6 or not controls(k,b,h):continue
            chord="Z" if set(k[d])&set("XC") else "X"
            head=k[:d]+tuple(change(x,"XCZV",chord) if set(x)&set("XCZV") else x for x in k[d:b-1])
            yield head+k[b:],h+12
            # Align the post-exit wall action and release separately from
            # the next dash. Preserve horizontal momentum past the wall.
            spans=list(runs(k,b,h))
            for i,j,key in sorted(spans,key=lambda v:("G" not in v[2],v[0])):
                for grow in (1,2,3,-1):
                    if j+grow<i:continue
                    options=[(a,z,c)for a,z,c in spans if a>=j]
                    for a,z,c in sorted(options,key=lambda v:(not set(v[2])&set("JK"),-v[0])):
                        for release in ("",c,change(c,"JKG",""),k[a-1]):
                            for n in (0,-1,1):
                                if z-a+n<0:continue
                                body=k[b:i]+(key,)*(j-i+grow)+k[j:a]+(release,)*(z-a+n)+k[z:h]
                                gap=len(body)-(h-b)
                                if abs(gap)>3:continue
                                for pre in (k[h-1],k[h] if h<self.end else k[h-1]):
                                    bridge=body[:h-b] if gap>=0 else body+(pre,)*(-gap)
                                    yield head+bridge+k[h:],h+14
                                if 0<=gap<=3 and h+gap<=self.end:
                                    yield head+body+k[h+gap:],h+14


def solve(s):
    import echo,launch,reserve
    w=Events(s)
    start=s.elapsed()
    if echo.run(w,s.limit):return
    if reserve.run(w,s.limit,neutral=False):return
    if w.search(launch.carry(w),"carry",start+.55*(s.limit-start)):return
    if w.search(w.dream(),"dream",start+.5*(s.limit-start)):return
    w.search(w.fall(),"fall",s.limit)
    s.log("events",phases=w.phases,n=len(w.seen))
