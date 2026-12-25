"""Retiring a surface: what the shipped declaration says, and what the alarm does.

``cron:devpost`` watched a job that was switched off on purpose on 2026-12-21,
and kept mailing a fault about it daily. Removing the surface from the
declaration is the whole retirement: the store still holds its old faults and an
open send record, and neither may page anybody again. ``cron:gcal-sync`` went the
same way on 2026-12-25, when its calendar was no longer in use.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from deadman.evidence.model import Evidence, Method, Observation
from deadman.ingest.arrival import COLLECTOR_ID, RECEIVED_AT
from deadman.scheduled.alerting import evaluate
from deadman.store.memory import InMemoryEvidenceStore
from deadman.verify.collector_liveness import assess
from deadman.verify.expectations import CollectorExpectation, load_expectations

DECLARATION = Path(__file__).parents[1] / "infra" / "collector" / "collectors.json"
NOW = datetime(2026, 12, 24, 4, 0, tzinfo=timezone.utc)
RETIRED = "cron:devpost"
KEPT = "cron:door"


class RecordingAlarm:
    def __init__(self) -> None:
        self.alerted: list[str] = []
        self.recovered: list[str] = []

    def alert(self, key: str, state: str, message: str, *, now: datetime | None = None) -> None:
        self.alerted.append(key)

    def recover(self, key: str, message: str, *, now: datetime | None = None) -> bool:
        self.recovered.append(key)
        return True


def _stored(surface: str, observation: Observation) -> Evidence:
    read_at = NOW - timedelta(minutes=5)
    return Evidence(
        surface=surface,
        observation=observation,
        method=Method.REPORTED,
        summary=f"{surface} is {observation.value}",
        source="test",
        read_at=read_at,
        detail={COLLECTOR_ID: "kevin-mac", RECEIVED_AT: read_at.isoformat()},
    )


def _sweep(surfaces: tuple[str, ...]) -> tuple[RecordingAlarm, tuple[str, ...]]:
    store = InMemoryEvidenceStore()
    store.append(_stored(RETIRED, Observation.FAULT))
    store.append(_stored(KEPT, Observation.HEALTHY))
    expectation = CollectorExpectation(
        collector_id="kevin-mac", interval_seconds=900.0, surfaces=surfaces
    )
    report = assess(store, [expectation], now=NOW)
    alarm = RecordingAlarm()
    evaluate(report, [], alarm, now=NOW)
    return alarm, report.undeclared


def test_the_shipped_declaration_drops_the_retired_and_keeps_every_other_surface() -> None:
    (mac,) = load_expectations(DECLARATION)

    assert mac.surfaces == (
        "host:mac/disk",
        "cron:morning-brief",
        "backup:baserow",
        "cron:comms-freshness",
        "service:staging-queue",
        "cron:kai-cadence",
        "cron:digest-hackfw",
        "cron:digest-tmb",
        "cron:digest-fwdao",
        "cron:door",
    )


def test_a_stored_fault_alarms_only_while_its_surface_is_declared() -> None:
    while_declared, _ = _sweep((RETIRED, KEPT))
    after_retirement, undeclared = _sweep((KEPT,))

    assert while_declared.alerted == [RETIRED]
    assert after_retirement.alerted == []
    assert RETIRED not in after_retirement.recovered
    assert undeclared == (RETIRED,)
