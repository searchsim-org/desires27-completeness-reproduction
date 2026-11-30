"""Dependency-preserving ordinal bounds for the fixed direct-synthesis comparator."""
from collections import Counter


def candidates(primary,secondary=None):
    allgrades={'F','P','A'}
    if primary=='U' or secondary=='U':return allgrades
    return {primary} if secondary is None else {primary,secondary}


def linear_bounds(bank,terms,metric):
    weights=Counter()
    for key,w in terms:weights[key]+=w
    low=high=0.
    for key,w in weights.items():
        values=[int(v=='F') if metric=='full' else int(v in ['F','P']) for v in bank[key]]
        a,b=min(values),max(values)
        low+=w*(a if w>=0 else b);high+=w*(b if w>=0 else a)
    return low,high
