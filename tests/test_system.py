from knurl import system


def test_status_reports_each_part(tmp_path, monkeypatch):
    rule, hook, older = tmp_path / "rule", tmp_path / "hook", tmp_path / "older"
    monkeypatch.setattr(system, "RULE", rule)
    monkeypatch.setattr(system, "HOOK", hook)
    monkeypatch.setattr(system, "OLDER_HOOK", older)
    monkeypatch.setattr(system, "logitech_access", lambda: False)
    monkeypatch.setattr(system, "bolt_receiver", lambda: True)
    access, sleep, needed = system.status()
    assert access.startswith("Not installed") and sleep == "Not installed" and needed
    older.write_text("x")
    assert system.status()[1].startswith("An older copy")
    rule.write_text("x")
    hook.write_text("x")
    assert system.status() == ("Installed", "Installed", False)


def test_sleep_fix_not_needed_without_bolt(tmp_path, monkeypatch):
    for name in ("RULE", "HOOK", "OLDER_HOOK"):
        monkeypatch.setattr(system, name, tmp_path / name)
    monkeypatch.setattr(system, "logitech_access", lambda: True)
    monkeypatch.setattr(system, "bolt_receiver", lambda: False)
    access, sleep, needed = system.status()
    assert access.startswith("Working") and sleep.startswith("Not needed") and not needed
