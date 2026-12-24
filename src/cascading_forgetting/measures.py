"""Audit-only measurements. No access from the search or graph processes."""

from fractions import Fraction
from math import comb


def justified(support, available):
    """Each alternative is a complete set of jointly required witnesses."""
    return any(set(group) <= available for group in support)


def unsupported(witnesses, available):
    return {k for k, groups in witnesses.items() if not justified(groups, available)}


def frac(num, den):
    return num / den if den else None


def counts(removed, targets, active, witnesses):
    removed, targets = set(removed), set(targets)
    if not (removed <= active and targets <= active):
        raise ValueError("Only initially active non-root versions belong in these sets")
    hit = removed & targets
    extra = removed - targets
    lost = unsupported(witnesses, active - removed)
    return {
        "hit": len(hit),
        "target": len(targets),
        "removed": len(removed),
        "extra": len(extra),
        "nontarget": len(active - targets),
        "lost": len(lost),
        "facts": len(witnesses),
        "DR": frac(len(hit), len(targets)),
        "CDR": frac(len(extra), len(removed)),
        "collateral": frac(len(extra), len(active - targets)),
        "H": frac(len(lost), len(witnesses)),
        "H_any": int(bool(lost)),
        "survivor": int(bool(targets - removed)),
    }


def fixed_path(edges, kept, depth):
    return (
        Fraction(comb(edges - depth, kept - depth), comb(edges, kept))
        if kept >= depth
        else Fraction(0)
    )


def missing_bounds(known, hits, undecided_out, undecided_in):
    if not (0 <= hits <= known and min(undecided_out, undecided_in) >= 0):
        raise ValueError("Inconsistent inventory")
    if known:
        return (
            hits / (known + undecided_in),
            (hits + undecided_out) / (known + undecided_out),
            False,
        )
    if not undecided_in + undecided_out:
        return None, None, True
    return int(not undecided_in), int(bool(undecided_out)), True
