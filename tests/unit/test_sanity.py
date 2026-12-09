"""Placeholder unit test; real ones (overlap math, timetable parsing) arrive with features."""

from osvitni.errors import NotFound, UpstreamError, ValidationError


def test_error_statuses():
    assert (ValidationError.status, NotFound.status, UpstreamError.status) == (400, 404, 502)
