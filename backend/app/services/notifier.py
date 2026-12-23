"""Notifier interface (claude.md B5, P2-D5).

The only implementation writes one structured log line. It is called after the
business transaction commits, best effort and without retries; a failure is
logged separately and never changes the recorded action or the API response.
It carries user ids and record ids only: no emails, names or free text.
No provider, queue or outbox. Nothing is delivered to anyone.
"""

import json
import logging
from typing import Protocol

log = logging.getLogger("peopleflow.notifier")
# Its own handler at INFO: under uvicorn the root logger shows WARNING and above
# only, which would drop the line. It still propagates (pytest's caplog).
if not log.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    log.addHandler(_handler)
log.setLevel(logging.INFO)


class Notifier(Protocol):
    def send(self, recipient_user_ids: list[int], kind: str, record_ids: dict[str, int]) -> None: ...


class LogNotifier:
    def send(self, recipient_user_ids: list[int], kind: str, record_ids: dict[str, int]) -> None:
        log.info(
            "notification %s",
            json.dumps(
                {"kind": kind, "recipient_user_ids": recipient_user_ids, "records": record_ids, "delivered": False},
                sort_keys=True,
            ),
        )


_notifier: Notifier = LogNotifier()


def get_notifier() -> Notifier:
    return _notifier


def set_notifier(notifier: Notifier) -> Notifier:
    """Replace the notifier (tests). Returns the previous one."""
    global _notifier
    previous, _notifier = _notifier, notifier
    return previous


def send_after_commit(recipient_user_ids: list[int], kind: str, record_ids: dict[str, int]) -> None:
    """Best effort: a failure is logged and swallowed, so the caller's 201 stands."""
    try:
        get_notifier().send(recipient_user_ids, kind, record_ids)
    except Exception:  # noqa: BLE001 - deliberately broad: a notifier must never fail the action
        log.exception("notifier failed for %s %s; the recorded action is unchanged", kind, record_ids)
