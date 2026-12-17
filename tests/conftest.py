import pytest


@pytest.fixture(autouse=True)
def _buffer_tests_run_with_the_lock_open(request, monkeypatch):
    """Buffer unit tests mock the network, so they may exercise the posting code paths.

    The real lock file stays locked (tests/test_documentary.py checks that).
    """
    if request.module.__name__.rsplit(".", 1)[-1] in {"test_buffer_publish", "test_buffer_schedule"}:
        monkeypatch.setattr("factflow.publishing_lock.is_locked", lambda path=None: False)


@pytest.fixture(autouse=True)
def _no_picture_retry_sleep(monkeypatch):
    from factflow import pictures

    monkeypatch.setattr(pictures.time, "sleep", lambda seconds: None)
