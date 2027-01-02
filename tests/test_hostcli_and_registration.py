"""The host bridge, registration and the feature-detection boundary."""

from __future__ import annotations

import contextvars
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import SESSION_A, ProfileServices
from hermes_sdk.testing import FakeServices, FakeSession, TestHost

from hermes_share import commands, hostcli, plugin, store
from hermes_share.commands import Runtime


def _completed(returncode=0, stdout="", stderr=""):
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def test_child_env_is_an_allowlist(fake_home, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak")
    monkeypatch.setenv("PYTHONPATH", "/somewhere")
    seen = {}
    monkeypatch.setattr(
        hostcli, "run", lambda argv, *, env, **_k: seen.update(env) or _completed(stdout="{}")
    )
    hostcli.export_session_jsonl("s")
    env = seen
    assert "OPENAI_API_KEY" not in env
    assert "PYTHONPATH" not in env
    assert "PATH" in env or os.name == "nt"
    assert env["HERMES_HOME"] == str(fake_home)


def test_child_env_never_inherits_a_session_binding(fake_home, monkeypatch):
    monkeypatch.setenv("HERMES_SESSION_KEY", "chat:123")
    assert "HERMES_SESSION_KEY" not in hostcli.child_env(hostcli.GH_ENV)


def test_import_help_detects_the_hermes_choice(fake_home, monkeypatch):
    monkeypatch.setattr(hostcli, "run", lambda *a, **k: _completed(stdout="  --from {claude,codex,hermes}\n"))
    assert hostcli.import_offers_hermes() is True


def test_import_help_says_no_when_only_foreign_sources(fake_home, monkeypatch):
    monkeypatch.setattr(hostcli, "run", lambda *a, **k: _completed(stdout="  --from {claude,codex}\n"))
    assert hostcli.import_offers_hermes() is False


def test_import_help_is_false_when_the_cli_cannot_run(fake_home, monkeypatch):
    def _boom(*a, **k):
        raise hostcli.HostCliError("nope")

    monkeypatch.setattr(hostcli, "run", _boom)
    assert hostcli.import_offers_hermes() is False


def test_export_failure_is_named(fake_home, monkeypatch):
    monkeypatch.setattr(hostcli, "run", lambda *a, **k: _completed(returncode=1, stderr="no such session\n"))
    with pytest.raises(hostcli.HostCliError) as excinfo:
        hostcli.export_session_jsonl("missing")
    assert "no such session" in str(excinfo.value)


def test_export_of_nothing_is_refused(fake_home, monkeypatch):
    monkeypatch.setattr(hostcli, "run", lambda *a, **k: _completed(stdout="   \n"))
    with pytest.raises(hostcli.HostCliError):
        hostcli.export_session_jsonl("empty")


def test_registration_declares_two_commands_and_nothing_else():
    declared = [(type(item).__name__, item.name) for item in plugin.plugin.extensions]
    assert sorted(declared) == [("SlashCommand", "share"), ("SlashCommand", "unshare")]
    assert plugin.plugin.declarations() == {
        "provides_tools": [],
        "provides_middleware": [],
        "provides_hooks": [],
    }


def test_the_commands_pass_the_callers_session_on(monkeypatch):
    seen: dict[str, object] = {}
    monkeypatch.setattr(plugin, "handle_share", lambda raw, **kwargs: seen.update(raw=raw, **kwargs) or "ok")
    services = FakeServices(session=FakeSession("s", key="k", surface="cli"))
    with TestHost(plugin.plugin, services=services) as host:
        assert host.run_command("share", "help") == "ok"
    assert (seen["raw"], seen["session_id"], seen["session_key"], seen["platform"]) == (
        "help",
        "s",
        "k",
        "cli",
    )
    assert isinstance(seen["rt"], Runtime)


def test_the_declared_command_answers(fake_home):
    with TestHost(plugin.plugin, services=FakeServices(session=FakeSession("s", surface="cli"))) as host:
        assert "/share confirm" in host.run_command("share", "help")
        assert "/share confirm" in host.run_command("unshare", "help")


def test_a_redaction_failure_writes_and_uploads_nothing(fake_home, seeded_store, export_double, recording_gh):
    out = commands.handle_share(
        "",
        rt=Runtime(ProfileServices(redact=False)),
        session_id=SESSION_A,
        session_key=SESSION_A,
        platform="cli",
    )
    assert "Nothing was" in out, out
    assert store.load_pending(SESSION_A, "share") is None
    assert not any((store.data_dir("previews")).iterdir())
    assert recording_gh.calls == []


def test_outside_a_command_there_is_no_data_root(fake_home):
    with pytest.raises(store.StateRootUnavailable):
        contextvars.Context().run(store.data_dir)  # a context no command is serving


def test_settings_are_read_through_the_context():
    assert (
        Runtime(ProfileServices(settings={"allow_gateway_import": True})).setting(
            "allow_gateway_import", False
        )
        is True
    )
    assert Runtime(ProfileServices()).setting("allow_gateway_import", False) is False


@pytest.mark.skipif(
    not os.environ.get("HERMES_TEST_HOST_BIN"),
    reason="set HERMES_TEST_HOST_BIN to a built hermes to run the live-CLI bridge test",
)
def test_export_through_the_real_cli(fake_home, seeded_store, monkeypatch):
    """The one test that spawns the real host binary, so the bridge is proven end to end."""
    bin_dir = str(Path(os.environ["HERMES_TEST_HOST_BIN"]).parent)
    monkeypatch.setenv("PATH", bin_dir + os.pathsep + os.environ.get("PATH", ""))
    text = hostcli.export_session_jsonl(SESSION_A)
    assert '"messages"' in text
    assert SESSION_A in text
