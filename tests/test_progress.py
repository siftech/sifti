"""ProgressLog: steps and their durations, fractions, parts, and throttling."""

from datetime import datetime, timedelta

import pytest

from sifti.progress import ProgressLog


def log_with_clock(interval=0.25):
    """A log whose time of day and timer the test moves by hand."""
    sent = []
    log = ProgressLog(on_change=sent.append, interval=interval)
    clock = {"now": datetime(2026, 11, 2, 9, 0, 0), "timer": 0.0}
    log._now = lambda: clock["now"]
    log._timer = lambda: clock["timer"]

    def advance(seconds):
        clock["now"] += timedelta(seconds=seconds)
        clock["timer"] += seconds

    return log, sent, advance


def test_steps_end_when_the_next_starts_and_carry_their_durations():
    log, sent, advance = log_with_clock()
    log.step("Loading 12,345 documents")
    advance(2.5)
    log.step("Embedding 9,876 claims", 0.3)
    state = log.state
    assert [step.message for step in state.steps] == [
        "Loading 12,345 documents",
        "Embedding 9,876 claims",
    ]
    assert state.steps[0].seconds == 2.5 and state.steps[1].ended is None
    assert state.active == 1 and state.percent == 30
    assert len(sent) == 2  # each new step is sent at once


def test_the_progress_protocol_starts_steps_or_moves_the_fraction():
    log, _, advance = log_with_clock(interval=0)
    log("Clustering 1,234 points", 0.5)
    advance(1)
    log("Clustering 1,234 points", 0.6)  # same message: a move, not a step
    log("Found 42 clusters", 1.0)
    assert [step.message for step in log.state.steps] == [
        "Clustering 1,234 points",
        "Found 42 clusters",
    ]


def test_parts_map_a_sub_task_onto_a_slice_of_the_whole():
    log, _, _ = log_with_clock(interval=0)
    part = log.part(0.2, 0.8)
    part("Reducing", 0.0)
    assert log.state.fraction == pytest.approx(0.2)
    part("Reducing", 0.5)
    assert log.state.fraction == pytest.approx(0.5)
    part("Done", 1.5)  # out of range: clamped to the part's end
    assert log.state.fraction == pytest.approx(0.8)
    with pytest.raises(ValueError, match="within 0 to 1"):
        log.part(0.5, 0.2)


def test_fractions_never_move_backwards():
    log, _, _ = log_with_clock(interval=0)
    log.step("A", 0.6)
    log.update(0.4)  # late or repeated: ignored
    assert log.state.fraction == 0.6


def test_updates_within_a_step_are_throttled_but_steps_are_not():
    log, sent, advance = log_with_clock(interval=1.0)
    log.step("Working", 0.1)
    advance(0.2)
    log.update(0.2)  # too soon after the step: held back
    advance(0.2)
    log.update(0.3)  # still too soon
    assert len(sent) == 1
    advance(1.0)
    log.update(0.4)  # long enough: sent, carrying the latest fraction
    assert len(sent) == 2 and sent[-1].fraction == 0.4
    log.step("Next")  # a new step: always sent
    assert len(sent) == 3


def test_finishing_ends_everything_at_one_hundred_percent():
    log, sent, advance = log_with_clock()
    log.step("Working", 0.5)
    advance(3)
    log.finish("Done: 42 clusters")
    state = log.state
    assert state.finished and state.percent == 100 and state.active is None
    assert state.steps[0].seconds == 3.0
    assert state.steps[-1].message == "Done: 42 clusters"
    assert state.steps[-1].seconds == 0.0  # a final message: no duration
    assert sent[-1] is not None and sent[-1].finished


def test_counting_clients_report_as_one_step_with_their_total():
    log, _, _ = log_with_clock(interval=0)
    report = log.counting("Scoring {total} text-claim pairs", 0.2, 0.6)
    report(0, 12000)
    report(6000, 12000)
    report(12000, 12000)
    state = log.state
    assert [step.message for step in state.steps] == ["Scoring 12,000 text-claim pairs"]
    assert state.fraction == pytest.approx(0.6)  # its slice's end
    nothing = log.counting("Scoring {total} pairs", 0.6, 0.7)
    nothing(0, 0)  # nothing to do: done at once, without dividing by zero
    assert log.state.fraction == pytest.approx(0.7)


def test_threads_reporting_a_new_message_at_once_start_one_step():
    import threading

    from sifti.progress import ProgressLog

    log = ProgressLog()
    log.step("Preparing")
    ready = threading.Barrier(16)

    def report(worker):
        ready.wait()  # all at the same moment, as a client's workers do
        log("Scoring 2,000 pairs", 0.1 + worker / 100)

    workers = [threading.Thread(target=report, args=(n,)) for n in range(16)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    messages = [step.message for step in log.state.steps]
    assert messages == ["Preparing", "Scoring 2,000 pairs"]  # started once
    assert log.state.fraction == 0.25  # every report counted
