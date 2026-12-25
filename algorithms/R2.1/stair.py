"""Alternative finish: clear the corner after a hyper and jump from a moving
platform across the shaft instead of climbing straight up the near wall.
"""
from itertools import product
from moves import bounds, dash, side


def climb(s, heart):
    k, f = s.k, s.frames
    last = f[heart-1]
    starts = [i for i in bounds(k[:heart]) if dash(k[i])]
    if len(starts) < 2:
        return
    u = next((i for i in reversed(starts) if "U" in k[i] and not side(k[i])), None)
    if u is None or heart-u < 19:
        return
    h = next((i for i in reversed(starts) if i < u and ("Z" in k[i] or "V" in k[i])), None)
    if h is None or h < 2 or u-h < 24 or not f[h].on_ground:
        return
    d = side(k[h+4])
    if not d or not any(f[i].vx == 0 and not f[i].on_ground for i in range(h+6,u)):
        return
    sign = 1 if d=="R" else -1
    back = "L" if d=="R" else "R"
    # Last landing can move by one frame when braking for the hyper.
    near = next((i for i in range(h+6,u) if f[i].on_ground),h+11)
    def approaches():
        filled = list(k[:h])
        for i in range(max(1,h-18),h-1):
            if k[i-1] == k[i+1] == d+"D" and k[i]=="D":
                filled[i] = d+"D"
        for setup,brake,dt in product(dict.fromkeys((tuple(filled),k[:h])),(2,0,1,3,4), (1,0,2,-1)):
            wait = max(0,near-h-5+dt)
            z = setup[:h-brake]+("D",)*max(0,brake-1)+("",)*min(brake,1)
            yield z + k[h:h+4]+(d+"J",)+(d,)*wait+(d+"J",)*10
    walls = {}
    for z,r in s.batch(approaches(), "approach", rows=h+7):
        for p,g in zip(r.frames,r.frames[1:]):
            if g.x is not None and p.vx*sign > 180 and g.vx == 0 and not g.on_ground and g.dashes:
                t = g.frame-s.origin-s.a
                walls.setdefault((t,g.x,round(g.y,2),g.vy), z[:t])
                break
    if not walls:
        s.log(phase="stair", walls=0)
        return
    # Climb one step; brake opposite before the next neutral walljump.
    # Use the moving floor itself as the next event detector.
    def vaults():
        for state,z in sorted(walls.items(), key=lambda row:abs(row[0][3]-7.5))[:2]:
            for hold,coast,grab in product((4,5,3), (4,3,5), (1,0)):
                a = z+(d+"G",)*grab+("KG",)*hold
                for turn in (("",d,back), (d,back)):
                    yield a+turn+("J","KG")+("",)*coast+(d,)*18
            for hang,clip,kick in product((3,2,4), (2,1,3), (2,3,1)):
                p = z+(d+"G","")+(back+"G",)*hang+("JG",d+"J")
                yield p+(d+"KG",)*clip+("K",)+(d+"K",)*kick+(d,)*18
    floors = {}
    early = []
    for z,r in s.batch(vaults(), "vault", rows=h+24, size=60):
        if z[-23] == "KG":
            early.append(z[:-18]+(d,)*6)
        elif z[-19] == d+"K":
            for drift in (6,5,7):
                early.append(z[:-18]+(d,)*drift+(d+"K",)*2)
        for g in r.frames:
            if g.x is None or not g.on_ground or g.vx*sign < 55 or g.y > f[h].y-10:
                continue
            t = g.frame-s.origin-s.a
            floors.setdefault((t,round(g.x,2),round(g.y,2),round(g.vx,1),z[t-10:t-6]),z[:t])
            break
    def leaps():
        for z in early[:84]:
            yield z+(d+"J",)*7
        for _,z in sorted(floors.items())[:72]:
            for offset in (-2,-1,0):
                a = z[:len(z)+offset]+(d,)*max(0,offset)
                yield a+(d+"J",)*7
    lifts = {}
    for z,r in s.batch(leaps(), "lift", rows=h+25):
        for g in r.frames:
            if (g.x is None or not g.on_ground or g.vy > -130 or not g.dashes
                    or abs(g.x-last.x) > 40):
                continue
            t = g.frame-s.origin-s.a
            lifts.setdefault((t,round(g.x,1),round(g.vx),round(g.vy)), z[:t])
            break
    s.log(phase="stair", walls=list(walls), floors=len(floors), lifts=len(lifts),
          first=sorted(lifts)[:5])
    def ascend():
        rank = lambda row: (abs(row[0][1]-last.x),row[0][0],-sign*row[0][2])
        top = sorted(lifts.items(),key=rank)
        speeds = [max(top,key=lambda row:sign*row[0][2])] if top else []
        if top:
            speeds += [min(top,key=lambda row:abs(row[0][2]*sign-142)+abs(row[0][1]-last.x))]
        for state,z in dict(speeds+top[:6]).items():
            # Estimate time to rise to the height of the original updash.
            n = round(60*(f[h].y-26-f[u].y)/abs(state[-1]))
            for delay in (n+1,n+2,n,n-1,n+3):
                if len(z)+delay+18 >= heart-s.best:
                    continue
                for release,letgo in product((4,1,0,2,3,5,6), (1,0)):
                    if release+letgo > delay:
                        continue
                    p = z+(d+"J",)*(delay-release-letgo)+("J",)*release+("",)*letgo
                    for wait in (1,0,2):
                        yield p+("UX",)*15+(back,)*wait+(back+"JG",)*3+(d+"DX",)*5
    for z,r in s.batch(ascend(), "summit", size=48):
        if r.stop == s.meta["terminal"][0] and r.time+s.cost < (s.meta["igt"]-s.best)*170000:
            if s.accept(z+("",)*max(0,r.count-len(z)), "summit"):
                break


def zipper(s):
    """Move the activation of a fast lift before its original frame. The
    alignment target is measured on the unedited route, not a target tape.
    """
    f = s.ref.frames
    strikes = [i for i in range(s.lo,min(s.hi,len(f))) if f[i].vx is not None
               and abs(f[i].vx) > 540 and "G" in s.base[i]]
    if not strikes:
        return
    m = strikes[0]
    start = max(s.lo,m-100)
    k = s.base
    moves = [i+start for i in bounds(k[start:m]) if dash(k[i+start])]
    if len(moves) < 2:
        return
    h,u = moves[-2:]
    if "U" not in k[u] or side(k[u]) or not 15 <= u-h <= 32 or not 34 <= m-u <= 62:
        return
    grip = next((i for i in range(u+6,m) if f[i].state=="Climb"), None)
    if grip is None or abs(f[u].x-f[grip].x) < 1:
        return
    d = "R" if f[m].vx > 0 else "L"
    back = "L" if d=="R" else "R"
    j = next((i for i in range(h+6,u) if f[i].on_ground),None)
    if not j or h < s.lo+2:
        return
    a = max(s.lo,h-20)
    s.focus(a, s.hi)
    def runups():
        # Steer the second jump to reach the wall directly on the updash.
        for slack,stop,span in product((1,0), (4,3,5,2,1,6,0), (5,4,6,3)):
            z = k[a:h-2]+(("",d) if slack else k[h-2:h])
            p = z+k[h:j-stop]+("",)*stop
            for pattern in (("J",d+"J"), (d+"J","J"), (d+"J",d+"J"), ("J","J")):
                q = (d+"DJ",)*2 + tuple(pattern[i%2] for i in range(span-2))
                yield p+q+(k[u],)*15
    aimed = {}
    for z,r in s.batch(runups(), "aim", size=64):
        if r.stop=="done" and r.last.vy == -120:
            key = (r.last.x,r.last.y)
            aimed.setdefault(key,z)
    top = sorted(aimed,key=lambda xy:abs(xy[0]-f[grip].x)+.1*abs(xy[1]-f[u+14].y))[:3]
    def launches():
        for xy in top:
            z = aimed[xy]
            for align,catch,hold in product((("",back,d,d),(d,back,d),("",back,d), (d,d)),
                                           (2,1,3), (3,2,1,4)):
                yield z+align+(back+"G",)*catch+("JG",)*hold+(d+"J","J")+("K",)*12
    pulls = {}
    for z,r in s.batch(launches(), "pull", rows=u-a+18):
        for g in r.frames:
            if g.vx == 130 or g.vx == -130:
                t = g.frame-s.origin-a
                pulls.setdefault((t,g.x,g.y), z[:t])
                break
    # A move of the lift itself is visible as displacement not explained by vx.
    finish = m
    while finish >= h and "G" in k[finish]:
        finish -= 1
    while finish < m and "G" not in k[finish]:
        finish += 1
    while finish < m and not any(j in k[finish] for j in "JK"):
        finish += 1
    target = f[m]
    def releases():
        for (t,_,_),p in list(pulls.items())[:8]:
            for jump,backtime in product((7,8,6,9,5),(1,2,0)):
                for saving in (3,2,1,4):
                    neutral = finish-a-saving-len(p)-jump+1-backtime-1
                    if neutral < 0:
                        continue
                    yield (p+("K",)*(jump-1)+("",)*neutral+(back,)*backtime
                           +(back+"G",)+k[finish:m+1])
    fast = {}
    tail = s.winner_full[m+1:]
    for z,r in s.batch(releases(), "stack",size=48):
        if r.stop!="done" or abs(r.last.vx-target.vx)>35:
            continue
        err = abs(r.last.x-target.x)+abs(r.last.y-target.y)
        fast.setdefault((len(z),err),z)
        if len(z) <= m-a-2 and err<2 and s.accept(z+tail,"zip"):
            return
    s.log(phase="zip", aim=top, pulls=len(pulls), stacks=len(fast), best=sorted(fast)[:3])
    for key,z in sorted(fast.items())[:14]:
        if s.accept(z+tail,"zip"):
            break


def launch(s):
    """Seek an earlier running jump before a fast horizontal lift. Rebuild
    only up to the next vertical dash and try to use the incumbent's tail.
    """
    f = s.ref.frames
    m = next((i for i in range(s.lo,min(s.hi,len(f))) if f[i].vx is not None
              and abs(f[i].vx)>540 and "G" in s.base[i]),None)
    if m is None:
        return
    w = s.winner_full
    a = max(s.lo,m-150)
    idx = [a+i for i in bounds(w[a:m]) if dash(w[a+i])]
    if len(idx)<3:
        return
    cross,h,u = idx[-3:]
    d = side(w[cross])
    if not d or "U" not in w[cross] or not 22<h-cross<52 or not 15<u-h<30:
        return
    j = next((i for i in reversed(range(a,cross)) if "G" in w[i]),None)
    if j is None:
        return
    while j>a and "G" in w[j-1]:
        j-=1
    if j-a<5 or not 1<=cross-j<=8:
        return
    back = "L" if d=="R" else "R"
    s.focus(a,s.hi)
    def approach():
        for down,hang,hold,coast in product((6,5,4), (1,2), (3,2), (3,2,4)):
            if j-down<a:
                continue
            z = w[a:j-down]+(d+"D",)*down+(d+"JG",)*hang+(d,)*(cross-j-hang)
            z += (d+"UX",)*13+(back,)+("JG",)*hold+("",)*coast
            for release in (2,1,3):
                p = z+(d,)*release+(d+"J",)*2
                if len(p)<h-a:
                    yield p+(d,)*(h-a-len(p))+("DX",)*4
    candidates = {}
    for z,r in s.batch(approach(),"relaunch"):
        if r.stop == "done" and r.last.state=="Dash" and r.last.on_ground:
            candidates.setdefault((r.last.x,r.last.y), z)
    ranked = sorted(candidates,key=lambda xy: (abs(xy[1]-f[h].y),-xy[0] if d=="R" else xy[0]))
    def lead():
        for key in sorted(ranked,key=lambda xy:abs(xy[0]-f[h].x-4*(1 if d=="R" else -1)))[:8]:
            z = candidates[key]
            for shift in (1,2):
                for hold,stop,coast in product((3,4,2), (3,4,2), (2,3,1)):
                    wait = u-h-4-shift-hold-stop-coast-6
                    if wait<0:
                        continue
                    p = z+(d+"J",)*hold+(d,)*wait+(d+"J",)+("",)*stop+(d,)*coast
                    yield p+w[u-5:u]+w[u:u+15]
    hits = {}
    goal = next((f[i].x for i in range(min(m,len(f)-1),u,-1) if f[i].state=="Climb"
                 and i < u+26),None)
    if goal is None:
        return
    for z,r in s.batch(lead(),"early_lift"):
        if r.stop=="done" and r.last.vy==-120:
            hits.setdefault((len(z),abs(r.last.x-goal),r.last.y), z)
            if abs(r.last.x-goal)<.15 and s.accept(z+w[u+15:],"early_lift"):
                return
    ranked = sorted(hits,key=lambda x:(x[1],x[0]))
    s.log(phase="launch", candidates=len(candidates), hits=len(hits), best=ranked[:3])
    for key in ranked[:12]:
        z = hits[key]
        if s.accept(z+w[u+15:],"early_lift"):
            break
