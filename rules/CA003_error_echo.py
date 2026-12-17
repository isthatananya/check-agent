"""Hitting the same error over and over."""
ID = "CA003"
NAME = "error echo"
SUMMARY = "the same error signature 3 or more times"
FIX_HINT = "This error has come back 3 times. Change approach: read the traceback's last frame and fix that, or revert."


def detect(steps):
    hits, seen = [], {}
    for i, s in enumerate(steps):
        sig = getattr(s, "error_sig", None)
        if s.error and sig:
            seen[sig] = seen.get(sig, 0) + 1
            if seen[sig] >= 3:
                hits.append(i)
    return hits
