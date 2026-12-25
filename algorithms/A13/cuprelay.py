"""A9. Spend a bounded first pass on rare physics patterns. Then use G9."""
import echo
import general
import launch
import reserve
import ricochet
import rebase
from special import Events


def solve(s):
    w=Events(s)
    start=s.elapsed()
    def by(ratio):
        return start+(s.limit-start)*ratio
    if w.end>=105 and rebase.search(s,by(.7)):return
    if 22<=w.end<=1050:
        if ricochet.run(w,by(.64)):return
        if w.f[0].state=="Dash" and w.end>100 and echo.run(w,by(.62)):return
        if reserve.run(w,by(.65)):return
        if w.search(launch.carry(w),"carry",by(.28)):return
        if w.search(w.dream(),"dream",by(.36)):return
        if w.dash and w.dash[0]<70 and w.f[w.dash[0]-1].vy>120:
            if w.search(w.fall(),"fall",by(.43)):
                # The first win has already been delivered. Keep its score in
                # the host ledger, restart a different neighborhood on the
                # original motion, and only emit strictly better solutions.
                initial=s.best
                emit=s.offer
                s.best,s.record,s.winner=0,s.ref,s.initial
                def better(patch,stage,**options):
                    old=s.best
                    s.best=max(initial,old)
                    if emit(patch,stage,**options):return True
                    s.best=old
                    return False
                s.offer=better
                try:
                    general.solve(s)
                finally:
                    s.best=max(s.best,initial)
                return
    s.log("relay",elapsed=s.elapsed()-start,seen=len(w.seen))
    if s.elapsed()<s.limit:
        general.solve(s)
