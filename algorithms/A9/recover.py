"""Bounded use of the measured pair model; only verified offers update best."""
from response import estimate,intercepts,apply
from search import Wave
from loom import Screen


def recover(s,until):
    w=Wave(s)
    screen=Screen(w)
    for n,mark in enumerate(intercepts(w)):
        if n>=5 or s.elapsed()>=until or s.best>w.start_gain:return
        total,good,order,_=estimate(w,mark,until,151+n)
        s.log("residual",mark=mark,probes=total,good=good,pairs=len(order))
        screen.search(((apply(w.k,p),("fit",)) for p in order[:32]),until,"pair")
