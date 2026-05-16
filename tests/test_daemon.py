import os

from codecomp.config import CodecompConfig, RedisSettings
from codecomp.daemon import DaemonSettings, daemon_status, start_daemon, stop_daemon
import codecomp.daemon as daemon_module


class FakeProcess:
    pid = 424242


def test_daemon_start_writes_pid_and_status(monkeypatch, tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    captured = {}

    def fake_popen(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return FakeProcess()

    monkeypatch.setattr(daemon_module.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(daemon_module, "_pid_is_running", lambda pid: pid == FakeProcess.pid)

    result = start_daemon(
        config,
        DaemonSettings(
            cwd=str(tmp_path),
            ingest_interval=1,
            distill_interval=2,
            lint_interval=3,
        ),
    )
    status = daemon_status(config)

    assert result["started"] is True
    assert status.running is True
    assert status.pid == FakeProcess.pid
    assert status.phase == "starting"
    assert captured["command"][:3] == [os.sys.executable, "-m", "codecomp.daemon"]
    assert "--ingest-interval" in captured["command"]


def test_daemon_start_is_idempotent_when_running(monkeypatch, tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    monkeypatch.setattr(daemon_module.subprocess, "Popen", lambda *args, **kwargs: FakeProcess())
    monkeypatch.setattr(daemon_module, "_pid_is_running", lambda pid: True)

    first = start_daemon(config, DaemonSettings(cwd=str(tmp_path)))
    second = start_daemon(config, DaemonSettings(cwd=str(tmp_path)))

    assert first["started"] is True
    assert second["started"] is False
    assert second["reason"] == "already_running"


def test_daemon_stop_cleans_pid(monkeypatch, tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    config.ensure_dirs()
    (config.state_dir / "daemon.pid").write_text("123", encoding="utf-8")
    calls = []

    monkeypatch.setattr(
        daemon_module,
        "_pid_is_running",
        lambda pid: len(calls) == 0,
    )
    monkeypatch.setattr(daemon_module.os, "kill", lambda pid, sig: calls.append((pid, sig)))

    result = stop_daemon(config, timeout=0.1)

    assert result["stopped"] is True
    assert not (config.state_dir / "daemon.pid").exists()
    assert calls
