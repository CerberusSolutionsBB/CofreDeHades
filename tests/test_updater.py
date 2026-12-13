"""Testes do verificador de atualização (HTTP mockado, sem rede)."""

import time

import pytest

from hades import config as cfgmod, updater


def fake_fetch(responses):
    """fetch(url) -> (status, dados) a partir de um dict por trecho da URL."""
    calls = []

    def fetch(url):
        calls.append(url)
        for trecho, resposta in responses.items():
            if trecho in url:
                if isinstance(resposta, Exception):
                    raise resposta
                return resposta
        raise AssertionError(f"URL inesperada: {url}")

    fetch.calls = calls
    return fetch


def release(tag, **extra):
    data = {
        "tag_name": tag,
        "html_url": f"https://github.com/{updater.REPO}/releases/tag/{tag}",
        "body": "Novidades da versão.",
        "draft": False,
        "prerelease": False,
        "assets": [],
    }
    data.update(extra)
    return data


@pytest.fixture()
def estado_isolado(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    return tmp_path


def test_parse_version_e_ordem_semver():
    assert updater.parse_version("v0.13.0") == (0, 13, 0)
    assert updater.parse_version("0.14.0") == (0, 14, 0)
    assert updater.parse_version("v1.0.0") == (1, 0, 0)
    assert updater.parse_version("v0.13.0") < updater.parse_version("v0.14.0")
    assert updater.parse_version("v0.14.0") < updater.parse_version("v1.0.0")
    assert updater.parse_version("v0.9.0") < updater.parse_version("v0.13.0")


@pytest.mark.parametrize("tag", ["", None, "lixo", "v1.2", "v0.14.0-rc1",
                                 "release-1", "v0.14"])
def test_parse_version_invalida(tag):
    assert updater.parse_version(tag) is None


def test_release_mais_nova_detecta_atualizacao():
    fetch = fake_fetch({"releases/latest": (200, release("v0.14.0"))})
    info = updater.check_for_update(current="0.13.0", fetch=fetch)
    assert info.available
    assert info.current == "0.13.0"
    assert info.latest == "0.14.0"
    assert info.url.endswith("/releases/tag/v0.14.0")
    assert info.notes == "Novidades da versão."
    assert info.source == "release"


def test_release_igual_ou_menor_nao_avisa():
    for tag in ("v0.13.0", "v0.12.0"):
        fetch = fake_fetch({"releases/latest": (200, release(tag))})
        info = updater.check_for_update(current="0.13.0", fetch=fetch)
        assert not info.available


def test_sem_release_cai_para_tags():
    fetch = fake_fetch({
        "releases/latest": (404, None),
        "/tags": (200, [{"name": "v0.12.0"}, {"name": "v0.14.0"},
                        {"name": "v0.13.0"}, {"name": "lixo"},
                        {"name": "v0.15.0-rc1"}]),
    })
    info = updater.check_for_update(current="0.13.0", fetch=fetch)
    assert info.available
    assert info.latest == "0.14.0"
    assert info.source == "tag"
    assert info.url.endswith("/releases/tag/v0.14.0")


def test_tags_sem_versao_valida_erro_claro():
    fetch = fake_fetch({
        "releases/latest": (404, None),
        "/tags": (200, [{"name": "nightly"}]),
    })
    with pytest.raises(updater.UpdateError):
        updater.check_for_update(
            current="0.13.0", fetch=fetch, fetch_refs=lambda: b"")


def test_api_limitada_cai_para_refs_do_git():
    fetch = fake_fetch({"releases/latest": (403, None)})
    refs = (b"00a0abc123 refs/tags/v0.13.0\n"
            b"00a0def456 refs/tags/v0.14.0^{}\n"
            b"00a0ghi789 refs/tags/v0.15.0-rc1\n")
    info = updater.check_for_update(
        current="0.13.0", fetch=fetch, fetch_refs=lambda: refs)
    assert info.available
    assert info.latest == "0.14.0"
    assert info.source == "tag"


def test_erro_de_rede_vira_update_error():
    fetch = fake_fetch({
        "releases/latest": updater.UpdateError("sem rede"),
    })

    def sem_refs():
        raise updater.UpdateError("sem rede")

    with pytest.raises(updater.UpdateError):
        updater.check_for_update(
            current="0.13.0", fetch=fetch, fetch_refs=sem_refs)


def test_asset_escolhido_pelo_sistema():
    assets = [
        {"name": "CofreDeHades-0.14.0-macos-arm64.zip",
         "browser_download_url": "https://exemplo/mac.zip"},
        {"name": "CofreDeHades-0.14.0-linux-x86_64.AppImage",
         "browser_download_url": "https://exemplo/linux.AppImage"},
        {"name": "SHA256SUMS.txt",
         "browser_download_url": "https://exemplo/somas.txt"},
    ]
    fetch = fake_fetch({
        "releases/latest": (200, release("v0.14.0", assets=assets)),
    })
    info = updater.check_for_update(
        current="0.13.0", fetch=fetch, system="Linux", machine="x86_64")
    assert info.asset_name.endswith(".AppImage")
    info = updater.check_for_update(
        current="0.13.0", fetch=fetch, system="Darwin", machine="arm64")
    assert info.asset_name.endswith("macos-arm64.zip")


def test_automatico_respeita_cache_diario(estado_isolado):
    fetch = fake_fetch({"releases/latest": (200, release("v0.14.0"))})
    agora = time.time()
    info = updater.check_automatic(fetch=fetch, current="0.13.0", now=agora)
    assert info is not None and info.available
    # Segunda abertura no mesmo dia: nem consulta de novo.
    chamadas = len(fetch.calls)
    assert updater.check_automatic(
        fetch=fetch, current="0.13.0", now=agora + 3600) is None
    assert len(fetch.calls) == chamadas
    # No dia seguinte, consulta de novo.
    info = updater.check_automatic(
        fetch=fetch, current="0.13.0",
        now=agora + updater.CHECK_INTERVAL_SECONDS + 1)
    assert info is not None and info.available


def test_automatico_desligado_e_silencioso_em_erro(estado_isolado):
    fetch = fake_fetch({"releases/latest": (200, release("v0.14.0"))})
    assert updater.check_automatic(
        enabled=False, fetch=fetch, current="0.13.0") is None
    assert fetch.calls == []

    fetch_erro = fake_fetch({
        "releases/latest": updater.UpdateError("sem rede"),
    })

    def sem_refs():
        raise updater.UpdateError("sem rede")

    assert updater.check_automatic(
        fetch=fetch_erro, fetch_refs=sem_refs, current="0.13.0") is None


def test_dispensar_versao(estado_isolado):
    updater.dismiss_version("0.14.0")
    fetch = fake_fetch({"releases/latest": (200, release("v0.14.0"))})
    assert updater.check_automatic(fetch=fetch, current="0.13.0") is None
    # Versão ainda mais nova volta a avisar.
    fetch = fake_fetch({"releases/latest": (200, release("v0.15.0"))})
    updater.record_check(now=time.time() - updater.CHECK_INTERVAL_SECONDS - 1)
    info = updater.check_automatic(fetch=fetch, current="0.13.0")
    assert info is not None and info.latest == "0.15.0"


def test_config_update_check_persiste(estado_isolado):
    cfg = cfgmod.load_config()
    assert cfg.update_check_enabled is True
    cfg.update_check_enabled = False
    cfgmod.save_config(cfg)
    assert cfgmod.load_config().update_check_enabled is False
