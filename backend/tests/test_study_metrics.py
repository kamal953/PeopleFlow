"""Phase 3, slice 3b: read-only study metrics (claude.md B5a, B8). Real PostgreSQL.

Every figure is compared with an independent SQL query, after the scripted
session moves have been made in Study S01 and other moves in Study S02.
"""

import json
import re

import pytest
from sqlalchemy import func, select, text

from app.db import SessionLocal
from app.models import Base, Blocker, Handoff, HandoffEvent, Intervention, User
from app.study_metrics import collect, main


@pytest.fixture
def session_played(call_s, study):
    """The scripted moves of steps 5, 6 and 8 in S01, and different moves in S02."""
    s = study
    moves = [
        ("implementation_manager", "POST", f"/initiatives/{s['initiative_v3_s01']}/interventions",
         {"action": "escalate", "blocker_id": s["blocker_v3_1_s01"], "note": "Escalated in the session."}, "s01"),
        ("warehouseops_manager", "POST", f"/initiatives/{s['initiative_v1_s01']}/interventions",
         {"action": "edit_handoff", "handoff_id": s["handoff_v1_3_4_s01"],
          "criteria": "The end-to-end test order includes a return label."}, "s01"),
        ("accountmgmt_manager", "PATCH", f"/blockers/{s['blocker_v3_1_s01']}",
         {"action": "resolve", "resolution_note": "Account list received."}, "s01"),
        # S02 does something else, so a missing org filter shows.
        ("hr", "POST", f"/initiatives/{s['initiative_v2_s02']}/interventions",
         {"action": "note", "handoff_id": s["handoff_v2_1_2_s02"], "note": "Other organization."}, "s02"),
        ("accountmgmt_manager", "PATCH", f"/blockers/{s['blocker_v4_4_s02']}",
         {"action": "resolve", "resolution_note": "Other organization."}, "s02"),
    ]
    for user, method, path, body, org in moves:
        r = call_s(user, method, path, body, org=org)
        assert r.status_code in (200, 201), r.text
    return s


def _measure(code="S01"):
    with SessionLocal() as session:
        at = session.execute(text("SELECT now()")).scalar_one()
        return collect(session, code, at), at


def _sql(sql, **params):
    with SessionLocal() as session:
        return session.execute(text(sql), params).mappings().all()


HOURS = "round((extract(epoch FROM ({end}) - ({start})) / 3600)::numeric, 2)"


def test_handoff_figures_match_independent_sql(session_played):
    m, at = _measure()
    rows = _sql(f"""
        WITH e AS (
          SELECT h.id,
                 (SELECT min(created_at) FROM handoff_events x WHERE x.org_id = h.org_id AND x.handoff_id = h.id
                   AND x.action = 'submit' AND x.created_at <= :at) AS first_submit,
                 (SELECT min(created_at) FROM handoff_events x WHERE x.org_id = h.org_id AND x.handoff_id = h.id
                   AND x.action = 'accept' AND x.created_at <= :at) AS accepted,
                 (SELECT count(*) FROM handoff_events x WHERE x.org_id = h.org_id AND x.handoff_id = h.id
                   AND x.action = 'return' AND x.created_at <= :at) AS returns
          FROM handoffs h JOIN organizations o ON o.id = h.org_id
          WHERE o.name = 'Study S01' AND h.created_at <= :at)
        SELECT id, returns, accepted IS NOT NULL AS accepted,
               CASE WHEN first_submit IS NULL THEN NULL
                    ELSE {HOURS.format(end="coalesce(accepted, :at)", start="first_submit")} END AS hours
        FROM e""", at=at)
    expected = {r["id"]: r for r in rows}
    got = {i["handoff_id"]: i for i in m["handoffs"]["items"]}
    assert set(got) == set(expected) and len(got) > 0
    for hid, item in got.items():
        assert item["return_events"] == expected[hid]["returns"]
        assert item["accepted"] == expected[hid]["accepted"]
        if expected[hid]["hours"] is None:
            assert item["hours_unaccepted"] is None
        else:
            assert item["hours_unaccepted"] == pytest.approx(float(expected[hid]["hours"]), abs=0.011)
    s = m["handoffs"]["summary"]
    assert s["handoffs"] == len(rows)
    assert s["return_events"] == sum(r["returns"] for r in rows) == 2
    assert s["returned_at_least_once"] == sum(1 for r in rows if r["returns"] > 0) == 1
    assert s["accepted"] == sum(1 for r in rows if r["accepted"])
    # The twice-returned handoff is still unaccepted at session end.
    assert got[session_played["handoff_v1_3_4_s01"]]["accepted"] is False


def test_blocker_figures_match_independent_sql(session_played):
    m, at = _measure()
    rows = _sql(f"""
        SELECT b.id, (b.resolved_at IS NULL OR b.resolved_at > :at) AS open,
               {HOURS.format(end="CASE WHEN b.resolved_at <= :at THEN b.resolved_at ELSE :at END",
                             start="b.created_at")} AS hours
        FROM blockers b JOIN organizations o ON o.id = b.org_id
        WHERE o.name = 'Study S01' AND b.created_at <= :at""", at=at)
    got = {i["blocker_id"]: i for i in m["blockers"]["items"]}
    assert set(got) == {r["id"] for r in rows} and len(rows) == 3
    for r in rows:
        assert got[r["id"]]["open_at_end"] == r["open"]
        assert got[r["id"]]["hours_open"] == pytest.approx(float(r["hours"]), abs=0.011)
    assert m["blockers"]["summary"] == {"blockers": 3, "resolved": 2, "open_at_end": 1}
    assert got[session_played["blocker_v4_4_s01"]]["open_at_end"] is True


INTERVENTION_SQL = """
    SELECT i.id,
           CASE WHEN i.blocker_id IS NOT NULL THEN
                  EXISTS (SELECT 1 FROM blockers b WHERE b.org_id = i.org_id AND b.id = i.blocker_id
                          AND b.resolved_at > i.created_at AND b.resolved_at <= :at)
                ELSE
                  EXISTS (SELECT 1 FROM handoff_events e WHERE e.org_id = i.org_id AND e.handoff_id = i.handoff_id
                          AND e.action = 'accept' AND e.created_at > i.created_at AND e.created_at <= :at)
           END AS closed
    FROM interventions i JOIN organizations o ON o.id = i.org_id
    WHERE o.name = :org AND i.created_at <= :at"""


def _closed_by_sql(org, at):
    return {r["id"]: r["closed"] for r in _sql(INTERVENTION_SQL, org=org, at=at)}


def _closed(m):
    return {i["intervention_id"]: i["target_closed_after_intervention"] for i in m["interventions"]["items"]}


def test_intervention_figures_match_independent_sql(session_played):
    m, at = _measure()
    assert _closed(m) == _closed_by_sql("Study S01", at)
    # Seeded escalation (open), seeded HR note (closed), step 5 escalation (closed), step 6 edit (open).
    assert m["interventions"]["summary"] == {
        "interventions": 4, "target_closed_after_intervention": 2, "target_still_open": 2}
    s = session_played
    by_target = {(i["target"], i["target_id"], i["action"]): i for i in m["interventions"]["items"]}
    assert by_target[("blocker", s["blocker_v3_1_s01"], "escalate")]["target_closed_after_intervention"] is True
    assert by_target[("blocker", s["blocker_v4_4_s01"], "escalate")]["target_closed_after_intervention"] is False
    assert by_target[("handoff", s["handoff_v1_3_4_s01"], "edit_handoff")]["target_closed_after_intervention"] is False
    assert m["proposed_interventions_accepted"]["status"] == "not applicable"


def test_a_handoff_counts_as_closed_only_once_accepted_after_the_intervention(call_s, study):
    """In S02: edit, submit, return (still open), then submit and accept (closed)."""
    handoff, org = study["handoff_v1_3_4_s02"], "s02"
    r = call_s("warehouseops_manager", "POST", f"/initiatives/{study['initiative_v1_s02']}/interventions",
               {"action": "edit_handoff", "handoff_id": handoff, "criteria": "Include a return label."}, org=org)
    assert r.status_code == 201, r.text
    edit = r.json()["id"]
    for user, body in (("integration_employee", {"action": "submit"}),
                       ("warehouseops_employee", {"action": "return", "reason": "Label still missing."})):
        assert call_s(user, "POST", f"/handoffs/{handoff}/events", body, org=org).status_code == 201
    m, at = _measure("S02")
    assert _closed(m) == _closed_by_sql("Study S02", at) and _closed(m)[edit] is False
    for user, body in (("integration_employee", {"action": "submit"}),
                       ("warehouseops_employee", {"action": "accept"})):
        assert call_s(user, "POST", f"/handoffs/{handoff}/events", body, org=org).status_code == 201
    m, at = _measure("S02")
    assert _closed(m) == _closed_by_sql("Study S02", at) and _closed(m)[edit] is True
    item = {i["handoff_id"]: i for i in m["handoffs"]["items"]}[handoff]
    assert (item["accepted"], item["return_events"]) == (True, 3)


def test_the_measurement_time_bounds_every_figure(session_played):
    """Measured at the step 6 edit, the later step 8 resolution is not counted."""
    with SessionLocal() as session:
        first = session.execute(
            select(func.min(Intervention.created_at)).where(
                Intervention.org_id == session_played["org_s01"], Intervention.action == "edit_handoff")
        ).scalar_one()
        m = collect(session, "S01", first)
    # At the edit's own timestamp the step 8 resolution has not happened yet.
    assert "edit_handoff" in {i["action"] for i in m["interventions"]["items"]}
    blockers = {b["blocker_id"]: b for b in m["blockers"]["items"]}
    assert blockers[session_played["blocker_v3_1_s01"]]["open_at_end"] is True


def test_the_script_writes_nothing_and_prints_both_formats(session_played, capsys):
    def counts():
        with SessionLocal() as session:
            return {t.name: session.execute(select(func.count()).select_from(t)).scalar_one()
                    for t in Base.metadata.sorted_tables}

    before = counts()
    assert main(["--org", "S01"]) == 0
    assert counts() == before
    out = capsys.readouterr().out
    payload, markdown = out.split("\n\n# Study metrics", 1)
    data = json.loads(payload)
    assert data["organization"] == "Study S01" and data["label"] == "Sample data"
    assert "Target closed after the intervention" in markdown and "because" not in markdown.replace(
        "never means 'because of it'", "")
    assert "Not applicable" in markdown


def test_the_output_carries_no_names_or_free_text(session_played, capsys):
    main(["--org", "S01"])
    out = capsys.readouterr().out
    org_ids = (session_played["org_s01"], session_played["org_s02"])
    with SessionLocal() as session:
        secrets = set(session.execute(select(User.name).where(User.org_id.in_(org_ids))).scalars())
        secrets |= set(session.execute(select(User.email).where(User.org_id.in_(org_ids))).scalars())
        secrets |= set(session.execute(select(Blocker.description).where(Blocker.org_id.in_(org_ids))).scalars())
        secrets |= {r for r in session.execute(select(Blocker.resolution_note).where(
            Blocker.org_id.in_(org_ids))).scalars() if r}
        secrets |= {r for r in session.execute(select(HandoffEvent.reason).where(
            HandoffEvent.org_id.in_(org_ids))).scalars() if r}
        secrets |= {n for n in session.execute(select(Intervention.note).where(
            Intervention.org_id.in_(org_ids))).scalars() if n}
        secrets |= set(session.execute(select(Handoff.criteria).where(Handoff.org_id.in_(org_ids))).scalars())
        secrets |= {c for c in session.execute(select(Intervention.previous_criteria).where(
            Intervention.org_id.in_(org_ids))).scalars() if c}
    leaked = [s for s in secrets if s in out]
    assert leaked == []


def test_only_study_organizations_can_be_measured(study, capsys, sc):
    for code in ("C", "Organization C", "S1", "S99"):
        assert main(["--org", code]) == 2
    assert "Study S99" in capsys.readouterr().err


def test_every_metrics_query_filters_on_the_study_organization(session_played):
    """Each statement the script runs (except the lookup of the organization by
    name) compares some table's org_id with the study organization's id."""
    from sqlalchemy import event

    from app.db import engine

    seen = []

    def record(conn, cursor, statement, parameters, context, executemany):
        seen.append((statement, parameters))

    event.listen(engine, "before_cursor_execute", record)
    try:
        _measure()
    finally:
        event.remove(engine, "before_cursor_execute", record)
    queries = [(s, p) for s, p in seen
               if re.search(r"\bFROM\b", s) and not re.search(r"\bFROM organizations\s+WHERE", s)]
    assert len(queries) == 6, [s for s, _ in queries]
    for statement, params in queries:
        filters = re.findall(r"\b\w+\.org_id = %\((\w+)\)s", statement)
        assert filters and all(params[name] == session_played["org_s01"] for name in filters), statement


def test_the_command_runs_with_its_output_redirected_to_a_file(session_played, tmp_path):
    """As the facilitator runs it: a separate process whose output goes to a file,
    which on Windows defaults to the ANSI code page (found in the pilot)."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    target = tmp_path / "metrics.txt"
    with target.open("wb") as out:
        run = subprocess.run([sys.executable, "-m", "app.study_metrics", "--org", "S01"],
                             cwd=Path(__file__).resolve().parents[1], env=env, stdout=out, stderr=subprocess.PIPE)
    assert run.returncode == 0, run.stderr.decode(errors="replace")
    text = target.read_text(encoding="utf-8")
    assert '"organization": "Study S01"' in text and "# Study metrics: Study S01 (Sample data)" in text
    assert "Integration -> Warehouse Operations" in text
