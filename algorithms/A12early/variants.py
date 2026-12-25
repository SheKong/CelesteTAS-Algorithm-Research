"""Short alternative routes triggered by contact geometry and velocity."""
from itertools import product

from moves import bounds, dash, side


def extra(s):
    k,f = s.k,s.frames
    n = len(k)
    if n<22 or n>200 or n >= s.used:
        return
    starts = [i for i in bounds(k) if dash(k[i])]
    if not starts:
        return
    u = starts[-1]
    d = side(k[u])
    if n-u<=4 and d and s.suffix and dash(s.suffix[0]) and abs(f[0].vx or 0)>130:
        yield from cutback(s,d,u)
    if d and "U" not in k[u] and "D" not in k[u] and u>15 and n-u<32:
        land = next((i for i,g in enumerate(f[:u]) if g.on_ground),None)
        jump = next((i for i,g in enumerate(f[:u]) if g.on_ground and g.vy < -125),None)
        if land and jump and 5 < jump-land < 40:
            yield from elevator(s,d,u,land,jump)
    if "U" in k[u] and not d and 7<n-u-14<26 and f[u+14].vy < -90:
        yield from walltop(s,u+14)
    if any(g.state == "DreamDash" for g in f[:n]) and s.suffix and dash(s.suffix[0]):
        yield from dream(s)


def cutback(s,d,u):
    k,f = s.k,s.frames
    rev = next((i for i,g in enumerate(f[:u]) if g.vx is not None
                and g.vx*(1 if d=="R" else -1)>80),None)
    if not rev:
        return
    left = "L" if d=="R" else "R"
    j = "J" if "J" in s.base[s.a-1] else "K"
    alt = "K" if j=="J" else "J"
    # Preserve the approach speed before braking in mid-air. The number of
    # rightward inputs is fitted to the observed end of the turn.
    for lead, gap, span in product((4,3,5,2,1,6), (8,7,9,6,10), (2,1,3,0)):
        a = (left+j,)+(left,)*(lead-1)
        drag = [alt]*gap
        for i in range(span):
            drag[-1-2*i] = left+alt
        for gain in (5,4,3,2,1,6,7):
            length = len(k)-lead-gap-gain
            if length>0:
                yield a+tuple(drag)+(d+alt,)*length


def delayed_lift(s,u,d,j,alt,rev):
    k,f = s.k,s.frames
    lift = next((i for i in range(u) if f[i].on_ground and f[i].vy < -160),None)
    swap = next((i for i in range(lift or 0,u-14) if alt in k[i]),None)
    if lift and swap and swap-lift>4:
        # Delay the lift jump and move the corner boost in the same direction,
        # compensating before the updash to keep its absolute time.
        drift = next((i for i in range(lift) if d not in k[i]),lift)
        for dt,wait,brake in product((1,0,2), (1,0,-1), (1,0,2)):
            run = drift+brake
            for head in (6,0,4,8):
                if run<head or run>lift+dt:
                    continue
                z = (d+j,)*head+(d,)*(run-head)+("D",)*(lift+dt-run)
                z += k[lift+1:swap]+(j,)*(1+wait-dt) if 1+wait>=dt else k[lift+1:swap-1]
                z += (alt,)+k[swap+1:u-wait]
                for up in (rev-u-1,rev-u,rev-u-2):
                    p = z+(d+j,)*up+k[rev:rev+3]+(d+j,)*3+(j,)*3+(d+alt+"G",)
                    for end in (1,0,2):
                        length = len(k)-1-len(p)-end
                        if length >= 0:
                            yield p+(d,)*length+("",)*end


def elevator(s,d,u,land,jump):
    k = s.k
    back = "L" if d=="R" else "R"
    # Allow a moving floor to carry the player up the wall without a jump.
    # Dash from the new height. Tune the horizontal drift independently.
    duration = next((i-u for i in range(u+1,len(k)) if not dash(k[i])), 10)
    for gain in (4,3,2,1,5,6):
        stop = u-gain//2
        tail = len(k)-gain-stop-duration-1
        if tail<0:
            continue
        for wait,brake,coast in product((5,4,6,3,7), (3,2,4,1), (5,4,6,3)):
            a = ("",)*land+(d,)+("",)*wait+(back,)*brake+("",)*coast
            for up in (4,3,5):
                if len(a)+up>stop:
                    continue
                yield (a+(d+"G",)*(stop-len(a)-up)+("UG",)*up+
                       (d+"Z",)*duration+(d+"J",)+(d,)*tail)


def walltop(s,u):
    k,f = s.k,s.frames
    d = "R" if f[u].vx>0 else "L"
    j = "J" if "J" in k[u] else "K"
    alt = "K" if j=="J" else "J"
    rev = next((i for i in range(u,len(k)) if side(k[i]) not in ("",d)),None)
    if not rev:
        return
    yield from delayed_lift(s,u,d,j,alt,rev)
    for delay,hold,release in product((1,0,2), (3,2,4,1), (3,2,4,0)):
        for head in (k[:u]+(d+j,)*(rev-u), k[:rev]):
            p = head+k[rev:rev+3]+(d+j,)*hold+(j,)*release+(d+alt+"G",)
            for gain in (1,2,3):
                remain = len(k)-len(p)-gain
                if remain>=delay:
                    yield p+(d,)*(remain-delay)+("",)*delay


def dream(s):
    k,f = s.k,s.frames
    grab = next((i for i in range(1,len(k)) if f[i].state=="Climb"),None)
    if grab is None or not s.suffix:
        return
    d = side(s.suffix[0])
    if not d:
        return
    start = next((i for i,v in enumerate(k) if dash(v)),None)
    enter = next((i for i,g in enumerate(f[:len(k)]) if g.state=="DreamDash"),None)
    end = next((i for i in range(enter or 0,len(k)) if f[i].state!="DreamDash"),None)
    if start and enter and end and start>=14 and end>enter and grab>end+25:
        back = "L" if d=="R" else "R"
        brake = next((i for i in range(start) if "D" in k[i]),start)
        run = next((i for i in range(end,len(k)) if k[i]==d+"D"),None)
        if run and run-end>=6:
            for lag,width in product((2,1,0,3), (7,6,5,8)):
                coast = brake-lag-width-2
                if coast<0:
                    continue
                pre = ("",)*width+(back+"K",)+("",)*coast+(back,)+(d+"D",)*(start-brake+lag)
                pre += k[start:enter]+("",)*(end-enter-1)
                for hold in (4,3,5,7):
                    mid = pre+(d+"J",)*hold+(d+"K",)*(run-end-hold)
                    for extend,early in product((3,2,4,1,0), (2,1,3,0)):
                        a = grab+extend
                        n = len(k)-a-2-early
                        if n>0 and a>len(mid):
                            yield mid+(d+"D",)*(a-len(mid))+("J",)+(d+"KG",)*n+(s.suffix[0],)*early
    for away,delay,early in product((1,2,0,3,4), (1,0,2), (2,1,3,0)):
        n = len(k)-1-early
        for lead in range(5,17):
            t = n-lead
            if t<away:
                continue
            for key in (d+"KG", d+"JG", d+"G"):
                yield k[:t-away]+("J",)*away+(key,)*(lead-delay)+(d,)*delay+(s.suffix[0],)*early
