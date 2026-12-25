"""Run a late-window search without re-simulating the long fixed approach on each probe."""
from types import SimpleNamespace
import wallchain
from special import Events
from __main__ import encode


def search(s,until):
    initial=Events(s)
    sites=list(wallchain.spots(initial))
    if not sites:return False
    s.log("cascades",count=len(sites))
    for site in reversed(sites):
        if s.elapsed()>=until:break
        start=max(0,site[0]-12)
        cut=s.a+start
        child=s.checkpoint(cut)
        try:
            r=child.run(encode(s.base[cut:]),time=True,stop_on_room=False,stop_on_cutscene=False)
            s.queries+=1
            s.frames+=len(r.frames)
            if r.warnings or r.time_reset or not r.times or r.partial or [r.stop,r.room,r.detail]!=s.m["terminal"]:continue
            spent=s.record.times[start-1] if start else 0
            if r.time+spent!=s.initial_time or len(r.frames)!=len(s.record.frames)-start:continue
            proxy=SimpleNamespace(record=r,initial=s.initial[start:],tail=s.tail,elapsed=s.elapsed,limit=until,
                                  start=s.start,a=cut,log=s.log,m=s.m,initial_time=r.time,best=0)
            def offer(z,stage,**kw):
                result=s.offer(s.initial[:start]+z,"cascade."+stage,**kw)
                proxy.best=s.best
                return result
            def batch(plans,stage,deadline,**kw):
                original=s.engine
                s.engine=child
                try:
                    for z in s.batch(plans,stage,deadline,**kw):
                        s.engine=original
                        yield z
                        s.engine=child
                finally:
                    s.engine=original
            proxy.offer=offer
            proxy.batch=batch
            wallchain.solve(proxy)
            if s.best:return True
        finally:
            child.close()
    return False
