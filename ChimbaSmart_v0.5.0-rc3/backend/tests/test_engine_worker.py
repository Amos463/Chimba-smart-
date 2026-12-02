from unittest.mock import Mock

import pytest

from app import engine_worker


def test_worker_launches_rq_console_script(monkeypatch):
    redis_url = "redis://redis:6379/0"
    monkeypatch.setenv("REDIS_URL", redis_url)
    thread = Mock()
    process = Mock()
    process.wait.return_value = 0
    process.poll.return_value = 0
    popen = Mock(return_value=process)

    monkeypatch.setattr(engine_worker.threading, "Thread", Mock(return_value=thread))
    monkeypatch.setattr(engine_worker.subprocess, "Popen", popen)
    monkeypatch.setattr(engine_worker.signal, "signal", Mock())

    with pytest.raises(SystemExit) as exit_info:
        engine_worker.main()

    assert exit_info.value.code == 0
    popen.assert_called_once_with(["rq", "worker", engine_worker.QUEUE, "--url", redis_url])
    thread.start.assert_called_once_with()
    thread.join.assert_called_once_with(timeout=5)
    engine_worker.STOP.clear()
