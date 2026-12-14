"""Spoken/typed durations -> seconds. Owner feedback: '.25 seconds', milliseconds and 'half a second' must all work."""
import pytest
from backend import timeparse as T


@pytest.mark.parametrize("text,seconds", [
    ("trim .25 seconds at the end", 0.25), ("trim 0.25 seconds", 0.25), ("0.25s", 0.25), ("1.5 sec", 1.5), ("3 secs", 3.0), ("2 seconds", 2.0),
    ("the last 250 milliseconds", 0.25), ("cut 250ms", 0.25), ("500 msec", 0.5), ("100 millis", 0.1),
    ("half a second", 0.5), ("half second", 0.5), ("half of a second", 0.5), ("a quarter second", 0.25), ("the final quarter of a second", 0.25),
    ("quarter second", 0.25), ("three quarters of a second", 0.75), ("three-quarters of a second", 0.75),
    ("a second", 1.0), ("one second", 1.0), ("the last second", 1.0), ("two seconds", 2.0), ("ten seconds", 10.0),
    ("a second and a half", 1.5), ("one and a half seconds", 1.5), ("a couple of seconds", 2.0), ("a couple seconds", 2.0),
    ("8 frames", 8 / 30), ("a frame", 1 / 30), ("2.5 seconds", 2.5), ("1,5 seconds", None),
])
def test_durations(text, seconds):
    r = T.find_duration(text)
    if seconds is None:
        assert r is None or r.seconds != 1.5
    else:
        assert r is not None and r.seconds == pytest.approx(seconds, abs=1e-6), text


@pytest.mark.parametrize("text", ["make it better", "trim it a little", "cut a few seconds", "remove some", "a tiny bit", "start at line 5", "line 12"])
def test_vague_or_missing_amounts_are_not_guessed(text):
    assert T.find_duration(text) is None


def test_vagueness_is_recognised_so_the_owner_can_be_asked():
    assert T.vague_amount("trim it a little at the end")
    assert T.vague_amount("cut a few seconds")
    assert not T.vague_amount("trim 2 seconds")


def test_the_matched_span_is_returned_so_the_rest_of_the_clause_can_be_read():
    r = T.find_duration("remove the last 250 milliseconds please")
    assert r.span_text == "250 milliseconds"
