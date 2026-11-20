from src.config.settings import Settings


def test_scheduler_settings_are_read_from_environment(monkeypatch):
    monkeypatch.setenv("ENABLE_SCHEDULED_CRAWLS", "true")
    monkeypatch.setenv("SCHEDULER_INTERVAL_SECONDS", "7")

    settings = Settings(_env_file=None)

    assert settings.enable_scheduled_crawls is True
    assert settings.scheduler_interval_seconds == 7
