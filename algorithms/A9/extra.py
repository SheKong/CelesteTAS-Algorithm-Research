"""Additional Ember operators. No simulator or process startup here."""
from itertools import groupby,islice


def runs(k):
    a=0
    for x,g in groupby(k):
        b=a+len(list(g))
        yield a,b,x
        a=b


def steer(x,d):
    return d+x.lstrip("LR")


def bounce(w):
    """A higher take-off speed can buy time on BOTH sides of a rebound."""
    k,f = w.k,w.f
    for a,b in zip([0]+w.dashes,w.dashes):
        if b+12>=len(k) or b-a<28 or abs(f[b+5][3])<200:
            continue
        for t in range(max(1,a),b-8):
            if not (f[t-1][4]>80 and f[t][4]<-130 and f[t][5]=="Normal"):
                continue
            d = "R" if f[b-1][1]>f[t][1] else "L"
            j = next((i for i in range(t-1,max(a-1,t-42),-1)
                      if abs(f[i][3])>110 and not set(k[i])-set("DU")),None)
            if j is None:
                continue
            # Find the following wall grab; its release affects the next coast.
            h = next((i for i in range(b+6,min(b+45,len(k))) if "G" in k[i] and
                      set(k[i])&set("JK") and f[i][4]<-90),None)
            if h is None or not set(k[b])&set("XCZV"):
                continue
            v = next((i for i in range(h+1,len(k)) if k[i]!=k[h]),None)
            if v is None or not set(k[v])&set("JK") or any(set(x)&set("SON") for x in k[j:v+1]):
                continue
            for n in (1,2):
                if j-n+1<a:
                    continue
                base = k[:j-n+1]+tuple(steer(x,d) for x in k[j-n+1:j+1])+k[j+1:b]
                for phase in (v-1,v,v-2,v+1):
                    if phase<=h or phase>=len(k):
                        continue
                    if phase>v and k[v+1]!=k[v]:
                        continue
                    pos = k[b+1:h]+(k[h],)*(phase-h)+(k[v],)*(max(v,phase)-phase)+k[max(v,phase):]
                    z = base+pos
                    yield z
                    c = next((i for i in w.dashes if i>v+10),None)
                    if not c or f[c-1][4]<100:
                        continue
                    hit = next((i for i in range(c-1,v,-1) if f[i][4]<140),v)+1
                    if not 0<c-hit<16 or any(set(key)-set("LRUDJK") for key in k[hit-1:c]):
                        continue
                    # Cover the acceleration cap and the reversal independently.
                    for width in range(1,min(10,c-hit+2)):
                        for r in (hit,hit-1,hit+1):
                            u = list(z)
                            for l in range(hit-1,c):
                                p = l-1
                                key = u[p].replace("D","")
                                if r<=l<r+width and "U" not in key:
                                    key = "".join(ch for ch in "LRUDJK" if ch=="D" or ch in key)
                                u[p]=key
                            yield tuple(u)


def takeoff(w):
    """Remove braking around a short dash and shift a subsequent ground jump."""
    k,f = w.k,w.f
    for a,b in zip(w.dashes,w.dashes[1:]):
        if not 10<=b-a<=44 or any(set(x)&set("SON") for x in k[a:b]):
            continue
        h=next((i for i in range(a+3,b) if f[i][5]!="Dash"),b)
        if h>=b-5 or f[h][4]>=0 or abs(f[h][3])<240:
            continue
        d="R" if f[h][3]>0 else "L"
        j=next((i for i in range(h+1,b) if f[i][4]<-90 and f[i-1][4]-f[i][4]>55),None)
        if j is None or not set(k[j])&set("JK"):
            continue
        # The launch must have a steering interruption; otherwise this operator
        # just reproduces the usual jump retiming sweep.
        opp="L" if d=="R" else "R"
        if not any(opp in x for x in k[max(0,a-5):j]):
            continue
        start=a
        while start and a-start<6 and not set(k[start-1])-set("LRD"):
            start-=1
        for back in (0,1):
            if a-back<start:
                continue
            q = k[:start]+tuple(steer(x,d) for x in k[start:a-back])+k[a-back:h]
            for gain in (1,2):
                for shift in (1,2,0,3,-1):
                    u=j+shift
                    if not h+1<u<b-gain:
                        continue
                    for leave in (1,2,3,0,4,6):
                        if leave>=b-gain-u:
                            continue
                        z = q+k[h:h+1]+(d,)*(u-h-1)+(k[j],)+(d+"J",)*(b-gain-u-leave-1)+(d,)*leave
                        yield z+k[b:]
                        if leave:
                            yield z[:-1]+("",)+k[b:]
                            yield z[:-1]+(opp,)+k[b:]


def refine(w,gen,until,name="rebound"):
    """Use the existing engine, scoring only complete replays. Absolute w.now deadline."""
    s = w.s
    it = iter(gen)
    seen = set()
    while w.now()<until and s.best==w.base:
        batch = []
        for z in it:
            if z not in seen and z!=w.k:
                seen.add(z)
                batch.append(z)
            if len(batch)>=28:
                break
        if not batch:
            break
        # w.check replays aligned exterior then tries the full actual suffix.
        for i in range(0,len(batch),12):
            if w.now()>=until or s.best!=w.base:
                break
            w.check([(0,0,z,len(z),1) for z in batch[i:i+12]],name)
    if seen:
        w.log(name,proposed=len(seen),gain=s.best-w.base)
    return s.best>w.base
