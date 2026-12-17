"""Coming back to the same file again and again without changing anything."""
ID = "CA002"
NAME = "read loop"
SUMMARY = "the same file opened 3 or more separate times with no edit in between"
FIX_HINT = "You have read this file enough. Write down what you expect to change, then edit or run something."


def detect(steps):
    # A visit = a run of consecutive views of one file (scrolling through it counts once).
    hits, visits, prev = [], {}, None
    for i, s in enumerate(steps):
        if s.action in ("edit", "edit_test", "create"):
            visits, prev = {}, None
            continue
        if s.action == "view" and s.target:
            if s.target != prev:
                visits[s.target] = visits.get(s.target, 0) + 1
                if visits[s.target] >= 3:
                    hits.append(i)
            prev = s.target
        else:
            prev = None
    return hits
