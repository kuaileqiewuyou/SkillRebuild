"""两代实验共享的统计口径。"""


def relative_recovery(hits, default_hits, target_hits):
    gap = target_hits - default_hits
    return (hits - default_hits) / gap if gap > 0 else None
