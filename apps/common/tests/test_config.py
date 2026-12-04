import pytest

from raozha_common import config

TEXT = "ports:\n  api: 9000\nlinks:\n  asr: ws://a:1\nlinks_docker:\n  asr: ws://b:2\n"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("RAOZHA_IN_DOCKER", raising=False)
    config.load.cache_clear()
    yield
    config.load.cache_clear()


def use(monkeypatch, tmp_path, text):
    (tmp_path / "c.yaml").write_text(text)
    monkeypatch.setenv("RAOZHA_CONFIG", str(tmp_path / "c.yaml"))


def test_ports_and_links(monkeypatch, tmp_path):
    use(monkeypatch, tmp_path, TEXT)
    assert config.port("api", 8000) == 9000 and config.port("web", 3000) == 3000
    assert config.link("asr", "x") == "ws://a:1" and config.link("embed", "x") == "x"


def test_docker_links(monkeypatch, tmp_path):
    use(monkeypatch, tmp_path, TEXT)
    monkeypatch.setenv("RAOZHA_IN_DOCKER", "1")
    assert config.link("asr", "x") == "ws://b:2"


def test_own_file_wins_over_example(monkeypatch, tmp_path):
    monkeypatch.delenv("RAOZHA_CONFIG", raising=False)
    (tmp_path / "config-example.yaml").write_text("ports:\n  api: 1\n")
    (tmp_path / "sub").mkdir()
    monkeypatch.chdir(tmp_path / "sub")
    assert config.port("api", 8000) == 1
    config.load.cache_clear()
    (tmp_path / "config.yaml").write_text("ports:\n  api: 2\n")
    assert config.port("api", 8000) == 2


def test_empty_means_no_file_and_bad_values_fail(monkeypatch, tmp_path):
    monkeypatch.setenv("RAOZHA_CONFIG", "")
    assert config.port("api", 8000) == 8000
    config.load.cache_clear()
    use(monkeypatch, tmp_path, "ports:\n  api: nope\n")
    with pytest.raises(ValueError):
        config.port("api", 8000)
