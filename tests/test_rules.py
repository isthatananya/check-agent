"""Rulebook: detection on synthetic runs, loading, and the evidence gate's outputs."""
import json
from pathlib import Path

from checkagent.adapters.base import Step
from checkagent.rules import ROOT, fire, load_rules

R = {r.ID: r for r in load_rules()}


def S(tok, target="", sig=None):
    return Step(action=tok.rstrip("!"), error=tok.endswith("!"), target=target, error_sig=sig)


def test_all_starter_rules_load():
    assert list(R) == ["CA001", "CA002", "CA003", "CA004", "CA005"]


def test_ca001_edit_reject_spiral():
    run = [S("view"), S("edit!"), S("edit!"), S("edit_test!"), S("view"), S("edit!")]
    assert R["CA001"].detect(run) == [2, 3]


def test_ca002_read_loop_counts_separate_visits():
    a, b = "pkg/a.py", "pkg/b.py"
    run = [S("view", a), S("view", a), S("view", b), S("view", a), S("search"), S("view", a)]
    # visits to a: [0-1], [3], [5] -> third visit at index 5
    assert R["CA002"].detect(run) == [5]
    assert R["CA002"].detect([S("view", a), S("view", b), S("view", a), S("edit", a), S("view", a)]) == []


def test_ca003_error_echo():
    run = [S("run_repro!", sig="x"), S("edit"), S("run_repro!", sig="x"), S("run_tests!", sig="y"), S("run_repro!", sig="x")]
    assert R["CA003"].detect(run) == [4]


def test_ca004_search_spiral():
    run = [S("search")] * 3 + [S("view")] * 4 + [S("edit")]
    assert R["CA004"].detect(run) == [5, 6]


def test_ca005_unverified_submit():
    assert R["CA005"].detect([S("edit"), S("submit")]) == [1]
    assert R["CA005"].detect([S("edit"), S("run_tests"), S("submit")]) == []
    assert R["CA005"].detect([S("edit"), S("run_tests!"), S("submit")]) == [2]
    assert R["CA005"].detect([S("view"), S("submit")]) == []


def test_fire_marks_active_and_status():
    hits = fire([S("edit!"), S("edit!")])
    assert hits[0]["id"] == "CA001" and hits[0]["active"] and hits[0]["at_steps"] == [2]
    assert hits[0]["status"] in ("passed", "unproven")
    assert not fire([S("edit!"), S("edit!"), S("view")])[0]["active"]


def test_results_file_matches_rules():
    res = json.loads((ROOT / "results" / "rules.json").read_text())
    assert [r["id"] for r in res["rules"]] == list(R)
    for r in res["rules"]:
        t = r["test"]
        if r["status"] == "passed":
            assert t["ci95"][1] < 0 and t["length_matched"]["ci95"][1] < 0
            assert t["hit_runs"] >= 50 and t["hit_tasks"] >= 10
            if "decision_matched" in t:
                assert t["decision_matched"]["ci95"][1] < 0
    md = (ROOT / "rules" / "RESULTS.md").read_text()
    main_table = md.split("### Decision-matched control")[0]
    assert main_table.count("| CA0") == len(R)


def test_ca005_decision_matched_control():
    """Matched on the state after the last edit, among runs that submitted: reported next to the raw effect."""
    res = json.loads((ROOT / "results" / "rules.json").read_text())
    ca5 = next(r for r in res["rules"] if r["id"] == "CA005")
    d = ca5["test"]["decision_matched"]
    assert d["risky_runs"] >= 50 and d["tasks"] >= 10 and d["ci95"][0] <= d["effect"] <= d["ci95"][1]
    if not d["ci95"][1] < 0:
        assert ca5["status"] == "unproven"
    others = [r for r in res["rules"] if r["id"] != "CA005"]
    assert all("decision_matched" not in r["test"] for r in others)
