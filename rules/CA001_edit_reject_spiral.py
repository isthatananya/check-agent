"""Edits keep getting rejected or erroring, back to back."""
ID = "CA001"
NAME = "edit-reject spiral"
SUMMARY = "2 or more consecutive edits that were rejected or errored"
FIX_HINT = "Stop editing. Re-read the exact lines you are changing (with line numbers), then make one small edit."


def detect(steps):
    hits, run = [], 0
    for i, s in enumerate(steps):
        if s.action in ("edit", "edit_test") and s.error:
            run += 1
            if run >= 2:
                hits.append(i)
        else:
            run = 0
    return hits
