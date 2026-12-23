"""Phase 3, slice 3c: the public study documents carry no answers (claude.md B5a).

The forbidden text is read from a freshly seeded study organization: department,
initiative and task names, every free-text field, and every account's name and
address. Nothing here reads or needs the private answer key.
"""

import re
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import Blocker, Department, Handoff, HandoffEvent, Initiative, Intervention, Task, User

ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS = ["STUDY_PROTOCOL.md", "STUDY_FACILITATOR_GUIDE.md", "STUDY_TASKS.md",
             "STUDY_QUESTIONNAIRE.md", "STUDY_RESULTS_TEMPLATE.md"]
LIMITS = ("A successful study supports one claim only: a small group of evaluators could "
          "understand and use this prototype under controlled conditions.")
STUDY_ADDRESS = re.compile(r"[\w.+-]+@s\d{2}\.study\.example", re.I)


def _text(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


@pytest.fixture
def forbidden(study, db) -> tuple[set[str], set[str]]:
    """(whole-word department names, phrases) from Study S01."""
    org = study["org_s01"]

    def values(column):
        return {v for v in db.execute(select(column).where(column.class_.org_id == org)).scalars() if v}

    departments = values(Department.name)
    titles = values(Initiative.title)
    phrases = (titles | {t.split(": ", 1)[1] for t in titles if ": " in t}
               | values(Task.title) | values(Blocker.description) | values(Blocker.resolution_note)
               | values(Handoff.criteria) | values(HandoffEvent.reason) | values(Intervention.note)
               | values(User.name) | values(User.email))
    assert departments and titles and len(phrases) > 20
    return departments, phrases


@pytest.mark.parametrize("name", DOCUMENTS)
def test_the_public_study_documents_name_no_answer_or_study_account(name, forbidden):
    departments, phrases = forbidden
    text = _text(name)
    lowered = text.lower()
    found = [d for d in departments if re.search(rf"\b{re.escape(d.lower())}\b", lowered)]
    found += [p for p in phrases if p.lower() in lowered]
    found += STUDY_ADDRESS.findall(text)
    assert found == [], f"{name} names {found}"


@pytest.mark.parametrize("name", ["STUDY_PROTOCOL.md", "STUDY_FACILITATOR_GUIDE.md", "STUDY_RESULTS_TEMPLATE.md"])
def test_the_study_documents_state_the_limits(name):
    text = " ".join(_text(name).split())
    assert LIMITS in text
    assert "does not establish product-market fit, operational improvement, causation by interventions, " \
           "or demand from any organization" in text


@pytest.mark.parametrize("name", DOCUMENTS)
def test_every_study_document_says_the_data_is_sample_data(name):
    assert "sample data" in _text(name).lower()

