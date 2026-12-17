"""Finishing without checking the last change."""
ID = "CA005"
NAME = "unverified submit"
SUMMARY = "submit with no clean test or script run after the last edit"
FIX_HINT = "Run the tests (or your repro script) on the final code before you finish."


def detect(steps):
    hits, last_edit, verified = [], None, False
    for i, s in enumerate(steps):
        if s.action == "edit":
            last_edit, verified = i, False
        elif s.action in ("run_tests", "run_repro") and not s.error and last_edit is not None:
            verified = True
        elif s.action == "submit" and last_edit is not None and not verified:
            hits.append(i)
    return hits


def decision(steps, states):
    """Decision-matched control (rules eval): the run's last edit before its final submit.

    Returns (state after that edit, took the risky branch) for runs that submit after
    an edit, else None. Runs are then compared only with same-task runs that left the
    same state and verified before submitting. Runs that never submitted drop out.
    """
    subs = [i for i, s in enumerate(steps) if s.action == "submit"]
    if not subs:
        return None
    last_sub = subs[-1]
    edits = [i for i in range(last_sub) if steps[i].action == "edit"]
    if not edits:
        return None
    e = edits[-1]
    verified = any(steps[i].action in ("run_tests", "run_repro") and not steps[i].error for i in range(e + 1, last_sub))
    return states[e], not verified
