"""Searching and reading for a long time without acting."""
ID = "CA004"
NAME = "search spiral"
SUMMARY = "6 or more consecutive search or view steps with no edit"
FIX_HINT = "Six looks without acting. Pick the most likely file, reproduce the bug or make an edit."


def detect(steps):
    hits, run = [], 0
    for i, s in enumerate(steps):
        if s.action in ("search", "view"):
            run += 1
            if run >= 6:
                hits.append(i)
        else:
            run = 0
    return hits
