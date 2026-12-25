"""Trade time into a launch for a different ejection, then retime the wall contact."""
from itertools import product,islice
from special import controls,change,err
from reserve import probe


def markers(w):
    k,f=w.k,w.f
    for event in range(14,w.end-23):
        if f[event].state!="Launch" or f[event-1].state=="Launch":continue
        if f[event-1].vy is None or f[event-1].vy<140 or f[event].vy>=0:continue
        a=event
        while a>1 and f[a-1].state=="Normal" and f[a-1].vy>=110:a-=1
        d=next((i for i in range(a,event) if "D" in k[i]),None)
        wall=next((i for i in range(event+8,min(w.end-1,event+113)) if f[i].state=="Climb"),None)
        if d is None or wall is None or event-d<10:continue
        if not controls(k,d,wall+1):continue
        yield d,event,wall


def fallplans(w,d,event,delta):
    f,k=w.f,w.k
    toward="R" if f[event-1].vx>0 else "L"
    span=event-d
    target=event+delta
    for first,rest,coast,brake in product((5,4,6,8,3,7,2),(8,6,10,4,5,9,3),(9,8,10,7,6,5,11),(1,0,2)):
        if first+rest+coast+brake>=span+delta:continue
        body=[toward+"D"]*(target-d)
        for i in range(first,first+rest):body[i]=toward
        for i in range(len(body)-coast,len(body)):body[i]=toward
        for i in range(len(body)-coast-brake,len(body)-coast):body[i]="D"
        yield k[:d]+tuple(body)+k[event:]


def tune(w,prefix,delta,event,wall):
    k,f=w.k,w.f
    toward="R" if f[event].vx>0 else "L"
    opp="L" if toward=="R" else "R"
    hold=next((i for i in range(event,wall) if toward in k[i]),None)
    if hold is None:return
    pause=next((i for i in range(hold,wall) if toward not in k[i]),None)
    if pause is None:return
    brake=next((i for i in range(pause,wall) if opp in k[i]),None)
    if brake is None:return
    for gain,shift,reverse,air,pulse in product((1,2),(-1,0,-2,1),(4,5,3,6,2,1),(0,-1,1,2),(2,0,1,3,4)):
        start=hold+delta
        stop=pause+shift
        left=brake+air
        n=wall-gain
        if not start<stop<=left<n-reverse:continue
        plan=list(prefix[:start])+[toward]*(stop-start)+[""]*(left-stop)+[opp+"D"]*reverse+["D"]*(n-left-reverse)
        if pulse:plan[n-pulse]=opp
        yield tuple(plan)+k[wall:],wall+28


def evaluate_front(w,candidates,delta,event,wall,until):
    # Measure a common landing under two horizontal braking schedules.
    # A fast rebound aimed at the wrong obstacle should not monopolize the beam.
    trials={}
    cut=wall+1
    for _,z in candidates:
        for i,(plan,_) in enumerate(islice(tune(w,z,delta,event,wall),16)):
            if i not in (0,5,10,15):continue
            trials.setdefault(plan,z)
    out={}
    for k,f,t in probe(w,trials,cut,"arc.sample",until,600):
        if f.state!="Climb":continue
        distance=err(f,w.f[wall+1])
        z=trials[k]
        if distance<out.get(z,1e6):out[z]=distance
    return sorted(out,key=out.get)[:12]


def run(w,until,late=True):
    s=w.s
    for d,event,wall in markers(w):
        groups={}
        for delta in ((1,0,-1,2) if late else (0,-1)):
            cand={}
            at=event+delta+2
            for z,f,t in probe(w,fallplans(w,d,event,delta),at,"arc.entry",until,132):
                if f.state!="Launch":continue
                cost=err(f,w.f[event+1])
                if cost>32:continue
                sig=(round(f.x,2),round(f.y,2),round(f.vx,2),round(f.vy,2),t)
                cand.setdefault(sig,(cost,z))
            groups[delta]=evaluate_front(w,cand.values(),delta,event,wall,until)
            s.log("impulse",event=event,wall=wall,delta=delta,states=len(cand),arrivals=len(groups[delta]))
        seq=[tune(w,z,delta,event,wall)for delta,row in groups.items() for z in row]
        def interleave():
            while seq:
                for it in seq.copy():
                    item=next(it,None)
                    if item is None:seq.remove(it)
                    else:yield item
        if w.search(interleave(),"arc.wall",until):return True
    return False
