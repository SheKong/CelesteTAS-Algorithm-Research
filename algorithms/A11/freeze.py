"""Extra freeze without demanding a shorter tape. All probes use real input."""
from motion import dash, edges, horiz
from search import gap, fingerprint, TICK


def injected(w, a, b):
    k=w.k
    d=horiz(k[a]) or horiz(k[b]) or ("R" if w.fr[b].x>=w.fr[a].x else "L")
    # Keep a second rising edge for the next dash if the two touch.
    c="C" if "X" in k[b] else "X"
    sign=d+"D"+c
    options=(sign,d+c,d+"Z",d+"U"+c,"U"+c,"D"+c)
    start=max(0,a+13)
    stops=range(start,b-5)
    anchors=[i for i in stops if w.fr[i-1].dashes and (w.fr[i-1].on_ground or
             i==start or w.fr[i-1].dashes!=w.fr[i-2].dashes or i==b-15)]
    times=list(dict.fromkeys(anchors+[a+15,b-15]+list(stops)))
    for width in (14,5,1,10):
        for i in times:
            if i<start or i>=b-4 or not w.fr[i-1].dashes:
                continue
            for key in options:
                n=min(b-i,width)
                yield k[:i]+(key,)*n+k[i+n:]


def cycles(w,starts):
    # Detect a repeated short dash/jump cell, then test whether extending
    # the rhythm replaces a slower flight. No map or card identities.
    k=w.k
    for j in range(2,len(starts)-1):
        a,b,c,d=starts[j-2:j+2]
        stride=b-a
        if not (13<=stride<=20 and c-b==stride and d-c>=stride*2
                and k[b:c]==k[a:b] and "D" in k[a] and "J" in k[c-1]):
            continue
        l=j-2
        while l>0 and starts[l]-starts[l-1]==stride:
            l-=1
        prior=starts[max(0,l-1)]
        first=starts[l]
        head=next((t for t in range(prior,first) if not dash(k[t])),first)
        for earlier in range(min(first-prior-stride,7),-1,-1):
            if first-earlier<=head:
                continue
            for lag in (0,1,2,3,4):
                q=k[:first-earlier]+k[first:c]+k[b:c]+(horiz(k[c]),)*lag
                for width in (stride-1,stride,stride-2,stride-3):
                    r=q+(k[c],)*width+(k[c-1],)*max(0,stride-width)
                    if len(r)>d:
                        continue
                    for follow in (horiz(k[c])+"J",horiz(k[c])+"UC",horiz(k[c])):
                        yield r+(follow,)*(d-len(r))+k[d:]


def freeze(w,until):
    s=w.s
    if s.elapsed()>=until:
        return
    starts=[i for i,f in enumerate(w.fr[:w.end])
            if f.state=="Dash" and (i==0 or w.fr[i-1].state!="Dash")]
    pairs=[(a,b) for a,b in zip(starts,starts[1:]) if 23<=b-a<=115 and
           any(f.dashes for f in w.fr[a+12:b-5]) and w.fr[a].x is not None and w.fr[b].x is not None]
    if not pairs:
        return
    if len(starts)>5:
        w.scan(cycles(w,starts),"cycle",s.elapsed()+.18*(until-s.elapsed()),look=38)
        if s.best>w.start_gain:
            return
    pools={}
    seq=[(a,b,iter(injected(w,a,b))) for a,b in pairs]
    finish=s.elapsed()+.62*(until-s.elapsed())
    # Interleave flight windows. A very long gap cannot exhaust the pass.
    while seq and s.elapsed()<finish:
        for a,b,it in list(seq):
            if s.elapsed()>=finish:
                break
            h=min(w.end,b+20)
            batch={}
            for _ in range(30):
                z=next(it,None)
                if z is None:
                    seq.remove((a,b,it))
                    break
                batch[z[:h]]=z
            for p,r in s.batch(batch,"extra",finish):
                if not r.time or r.warnings or r.time_reset or not r.last:
                    continue
                if r.stop==s.m["terminal"][0]:
                    if r.time<s.initial_time-s.best*TICK and s.offer(batch[p]+w.root[w.end:],"extra",pad=True):
                        return
                    continue
                if r.stop!="done" or r.last.x is None or w.tick(h)<=r.time//TICK:
                    continue
                dist=gap(r.last,w.fr[h-1])
                sig=(b,fingerprint(r.last),r.time)
                if sig in pools:
                    continue
                pools[sig]=(dist,b,batch[p])
                if dist<8 and s.offer(batch[p]+w.root[w.end:],"extra",pad=True):
                    return
    def repair():
        picks=sorted(pools.values())[:16]
        for amount in (-1,1,-2,2,-3,3,-5,5):
            for dist,b,z in picks:
                for i in edges(z):
                    if i==0 or abs(i-b)>20:
                        continue
                    l,r=sorted((i,i+amount))
                    if 0<=l and r<=len(z):
                        yield z[:l]+(z[i] if amount<0 else z[i-1],)*(r-l)+z[r:]
    s.log("freeze",gaps=len(pairs),frontier=len(pools),
          nearest=round(min((p[0] for p in pools.values()),default=-1),2))
    w.scan(repair(),"rephase",until,look=45)
