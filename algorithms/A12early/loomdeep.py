"""Counterfactual release timing, after the feedback beam has caught a lift."""
from math import copysign

if __package__:
    from .motion import dash, edges, horiz
    from .weft import project, valid
    from .flight import test_gate
else:
    from motion import dash, edges, horiz
    from weft import project, valid
    from flight import test_gate


def releases(w,t):
    k=w.k
    es=edges(k)
    a=next((i for i in es if i>t and project(k[i],2)),len(k))
    b=next((i for i in es if i>a and not project(k[i],2)),len(k))
    u=next((i for i in es if i>a and dash(k[i])),len(k))
    if not 5<=u-b<=40 or u>=len(k) or not valid(k,a,u+1) or not horiz(k[b]):
        return None
    return a,b,u


def taps(w,b,u):
    # Place an optional short hold where the engine can change the
    # ascent / descent rate. Never inject a pause or change a clock.
    k=w.k
    d=horiz(k[b])
    spots=[i-b for i in range(b+1,u) if abs(w.fr[i-1].vy or 0)<=42]
    for early in (1,):
        n=u-b-early
        base=(d,)*n
        for j in [-1]+spots:
            for held in ((0,) if j<0 else (1,2)):
                for down in (0,1,2):
                    if n<down or j+held>n-down:
                        continue
                    z=list(base)
                    if held:
                        z[j:j+held]=[d+"J"]*held
                    if down:
                        z[-down:]=[d+"D"]*down
                    yield tuple(z)+(k[u],),("tap",early,j,held,down)


def pool(w,paths,b,until,debug):
    s=w.s
    k=w.k
    base=w.fr[b-1]
    sign=copysign(1,base.vx or 1)
    rows={}
    counts={}
    for z,r in s.batch(paths,"release",until,size=40):
        f=r.last
        if debug:
            key=(r.stop,round(f.vx) if f and f.vx is not None else 0)
            counts[str(key)]=counts.get(str(key),0)+1
        if not f or r.stop!="done" or f.x is None or r.time_reset or r.warnings:
            continue
        g=w.tick(b)-r.time//170000
        dx=(f.x-base.x)*sign
        dy=f.y-base.y
        dv=(f.vx-base.vx)*sign
        if debug:
            kf=str((round(dx,1),round(dv,1),round(f.vy)))
            counts[kf]=counts.get(kf,0)+1
        if dx<-1 or abs(dy)>5 or f.dashes!=base.dashes or abs(f.vy-base.vy)>15:
            continue
        # Balancing height and horizontal lead protects early releases
        # which intentionally leave the original trajectory.
        cost=-dx-.025*dv+.08*abs(dy)-.2*g
        key=(round(dx*12),round(dy*24),round(dv*2),g)
        if key not in rows or cost<rows[key][0]:
            rows[key]=(cost,z,f)
    best=sorted(rows.values(),key=lambda x:x[0])
    if debug:
        s.log("release",states=len(best),stops=counts,top=[[round(c,3),round(f.x-base.x,3),
              round(f.y-base.y,3),round(f.vx-base.vx,3)] for c,_,f in best[:12]])
    return best


def cross(w,rows,b,u,until,debug):
    # Measure one column and one row of the response matrix. On an
    # unimpeded flight position deltas propagate; collisions break that
    # assumption, so always replay selected cross-products.
    s=w.s
    target=w.fr[u]
    tests=list(taps(w,b,u))
    frontier={}
    anchors={}
    for cost,head,f in rows:
        key=(round(f.vx*2),round(f.vy*2),len(head))
        anchors.setdefault(key,(head,f))
    for key,(head,anchor) in list(anchors.items())[:1]:
        for (_,p), (z,r) in zip(tests,s.batch((head+q for q,_ in tests),"effect",until,size=40)):
            h=r.last
            if (not h or r.stop!="done" or h.state!=target.state or h.x is None or
                    r.warnings or r.time_reset or not r.time):
                continue
            gain=w.tick(u+1)-r.time//170000
            if gain<=s.best-w.start_gain:
                continue
            for _,other,f in rows:
                if key!=(round(f.vx*2),round(f.vy*2),len(other)):
                    continue
                dx=h.x-target.x+f.x-anchor.x
                dy=h.y-target.y+f.y-anchor.y
                dist=abs(dx)+abs(dy)
                tag=(round(dx*20),round(dy*32),gain)
                if tag not in frontier or dist<frontier[tag][0]:
                    path=other+z[len(head):]+w.k[u+1:]
                    frontier[tag]=(dist,path,p)
    planned=sorted(frontier.values(),key=lambda row:row[0])
    if debug:
        s.log("effects",anchors=len(anchors),size=len(planned),
              best=[(round(d,3),p) for d,z,p in planned[:8]])
    yield from ((z,p) for d,z,p in planned[:140])


def deepen(w,carry,mark,t,until,debug=False):
    spec=releases(w,t)
    if not spec:
        return
    a,b,u=spec
    if b<mark or w.s.elapsed()>=until:
        return
    paths=(z+w.k[mark:b] for c,z in carry if c<6)
    held=pool(w,paths,b,until,debug)
    if held and w.s.elapsed()<until:
        test_gate(w,cross(w,held,b,u,until,debug),until,"double",debug,False)
