"""Verificador de atualização do Cofre de Hades.

As versões ficam publicadas no GitHub do projeto, cada uma com a sua
tag (regra do Luiz). Este módulo pergunta ao GitHub qual é a versão
mais recente e compara com a versão instalada:

- primeiro tenta a Release mais recente
  (``/repos/<repo>/releases/latest``), que traz notas e arquivos
  anexos (executáveis) quando existirem;
- se ainda não houver Release publicada (404), usa a tag de versão
  mais recente (``/repos/<repo>/tags``), para funcionar desde já.

Ele só avisa: nada é baixado nem instalado automaticamente. Baixar e
instalar continua manual, com o usuário no controle — importante num
programa que guarda arquivos e pede a senha do cofre.

A verificação automática acontece no máximo uma vez por dia (o
instante da última tentativa fica em ``update-state.json`` na pasta
de dados, junto da versão dispensada pelo botão "Agora não"). A
verificação manual (``hades update`` ou botão na interface) sempre
consulta. Falha de rede na verificação automática é silenciosa e
nunca trava a abertura do programa.
"""

from __future__ import annotations

import json
import platform
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import __version__, config as cfgmod

REPO = "CerberusSolutionsBB/CofreDeHades"
API_BASE = f"https://api.github.com/repos/{REPO}"
RELEASES_LATEST_URL = f"{API_BASE}/releases/latest"
TAGS_URL = f"{API_BASE}/tags?per_page=100"
RELEASES_PAGE_URL = f"https://github.com/{REPO}/releases"
# Alternativa sem a API (que tem limite de consultas por IP sem login):
# o próprio protocolo do Git lista as tags do repositório público.
REFS_URL = f"https://github.com/{REPO}.git/info/refs?service=git-upload-pack"
CHECK_INTERVAL_SECONDS = 24 * 60 * 60
REQUEST_TIMEOUT_SECONDS = 5

_VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


class UpdateError(Exception):
    """Não foi possível verificar atualizações (rede, API, formato)."""


@dataclass(frozen=True)
class UpdateInfo:
    current: str
    latest: str
    available: bool
    url: str
    notes: str = ""
    asset_name: str | None = None
    asset_url: str | None = None
    source: str = "release"  # "release" ou "tag"


def parse_version(text: str | None) -> tuple[int, int, int] | None:
    """'v0.14.0' -> (0, 14, 0); qualquer outra coisa -> None.

    Tags de pré-lançamento (ex.: v0.14.0-rc1) retornam None de
    propósito: o verificador só anuncia versões finais.
    """
    match = _VERSION_RE.match((text or "").strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def format_version(version: tuple[int, int, int]) -> str:
    return ".".join(str(part) for part in version)


def _fetch_json(url: str):
    """GET JSON na API do GitHub. Retorna (status, dados)."""
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"CofreDeHades/{__version__} (+verificador-de-atualizacao)",
        },
    )
    try:
        with urllib.request.urlopen(
            request, timeout=REQUEST_TIMEOUT_SECONDS
        ) as response:
            return response.status, json.loads(
                response.read().decode("utf-8")
            )
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return 404, None
        raise UpdateError(
            f"o GitHub respondeu com erro {exc.code} ao verificar "
            "atualizações"
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError(
            "não consegui falar com o GitHub para verificar "
            f"atualizações ({exc})"
        ) from exc
    except (ValueError, UnicodeDecodeError) as exc:
        raise UpdateError(
            "a resposta do GitHub veio num formato inesperado"
        ) from exc


def _pick_asset(assets, system: str, machine: str):
    """Escolhe o anexo da release adequado a este computador, se houver."""
    if not isinstance(assets, list) or not assets:
        return None, None
    system_keys = {
        "Linux": ("linux", "appimage"),
        "Darwin": ("macos", "mac", "darwin", ".app", ".dmg"),
        "Windows": ("windows", "win64", ".exe", ".msi"),
    }.get(system, ())
    machine = (machine or "").lower()
    arch_keys = ("arm64", "aarch64") if machine in ("arm64", "aarch64") \
        else ("x86_64", "amd64", "x64")
    best = None
    best_score = 0
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        url = asset.get("browser_download_url")
        if not name or not url:
            continue
        lowered = name.lower()
        score = 0
        if any(key in lowered for key in system_keys):
            score += 2
        if any(key in lowered for key in arch_keys):
            score += 1
        if score > best_score:
            best, best_score = (name, url), score
    return best if best else (None, None)


def _info_from_release(data, current: tuple[int, int, int],
                       system: str, machine: str) -> UpdateInfo | None:
    if not isinstance(data, dict):
        return None
    if data.get("draft") or data.get("prerelease"):
        return None
    latest = parse_version(data.get("tag_name"))
    if latest is None:
        return None
    asset_name, asset_url = _pick_asset(data.get("assets"), system, machine)
    return UpdateInfo(
        current=format_version(current),
        latest=format_version(latest),
        available=latest > current,
        url=str(data.get("html_url") or RELEASES_PAGE_URL),
        notes=str(data.get("body") or "").strip(),
        asset_name=asset_name,
        asset_url=asset_url,
        source="release",
    )


def _info_from_tags(data, current: tuple[int, int, int]) -> UpdateInfo | None:
    if not isinstance(data, list):
        return None
    versions = []
    for item in data:
        if isinstance(item, dict):
            parsed = parse_version(item.get("name"))
            if parsed is not None:
                versions.append(parsed)
    if not versions:
        return None
    latest = max(versions)
    return UpdateInfo(
        current=format_version(current),
        latest=format_version(latest),
        available=latest > current,
        url=f"{RELEASES_PAGE_URL}/tag/v{format_version(latest)}",
        source="tag",
    )


def _fetch_refs() -> bytes:
    request = urllib.request.Request(
        REFS_URL,
        headers={"User-Agent": f"CofreDeHades/{__version__} "
                               "(+verificador-de-atualizacao)"},
    )
    try:
        with urllib.request.urlopen(
            request, timeout=REQUEST_TIMEOUT_SECONDS
        ) as response:
            return response.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError(
            f"não consegui listar as versões no GitHub ({exc})"
        ) from exc


def _info_from_refs(data, current: tuple[int, int, int]) -> UpdateInfo | None:
    text = data.decode("utf-8", errors="ignore") \
        if isinstance(data, (bytes, bytearray)) else str(data or "")
    versions = []
    for name in re.findall(r"refs/tags/(v\d+\.\d+\.\d+)(?![\w.-])", text):
        parsed = parse_version(name)
        if parsed is not None:
            versions.append(parsed)
    if not versions:
        return None
    latest = max(versions)
    return UpdateInfo(
        current=format_version(current),
        latest=format_version(latest),
        available=latest > current,
        url=f"{RELEASES_PAGE_URL}/tag/v{format_version(latest)}",
        source="tag",
    )


def check_for_update(current: str = __version__, fetch=None,
                     fetch_refs=None,
                     system: str | None = None,
                     machine: str | None = None) -> UpdateInfo:
    """Consulta o GitHub e compara com a versão instalada.

    ``fetch(url) -> (status, dados)`` e ``fetch_refs() -> bytes`` são
    injetáveis para testes sem rede. Levanta UpdateError se não der
    para verificar de nenhum jeito.
    """
    current_parsed = parse_version(current)
    if current_parsed is None:
        raise UpdateError(f"versão instalada desconhecida: {current!r}")
    fetch = fetch or _fetch_json
    fetch_refs = fetch_refs or _fetch_refs
    system = system or platform.system()
    machine = machine if machine is not None else platform.machine()

    api_error: UpdateError | None = None
    try:
        status, data = fetch(RELEASES_LATEST_URL)
        if status == 200:
            info = _info_from_release(data, current_parsed, system, machine)
            if info is not None:
                return info
            # Release em formato inesperado: tenta pelas tags.
        elif status != 404:
            raise UpdateError(
                "o GitHub respondeu com erro "
                f"{status} ao verificar atualizações"
                + (" (limite de consultas da API atingido)"
                   if status in (403, 429) else "")
            )
        status, data = fetch(TAGS_URL)
        if status != 200:
            raise UpdateError(
                "o GitHub respondeu com erro "
                f"{status} ao verificar atualizações"
                + (" (limite de consultas da API atingido)"
                   if status in (403, 429) else "")
            )
        info = _info_from_tags(data, current_parsed)
        if info is not None:
            return info
        api_error = UpdateError(
            "não encontrei nenhuma versão publicada no GitHub do projeto")
    except UpdateError as exc:
        api_error = exc

    # API indisponível/limitada: lista as tags pelo protocolo do Git,
    # que não tem o limite de consultas da API.
    try:
        info = _info_from_refs(fetch_refs(), current_parsed)
    except UpdateError:
        info = None
    if info is not None:
        return info
    raise api_error or UpdateError("não deu para verificar atualizações")


# ---------- estado local (cache diário + versão dispensada) ----------

def state_path() -> Path:
    return cfgmod.data_dir() / "update-state.json"


def load_state() -> dict:
    try:
        raw = json.loads(state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def save_state(state: dict) -> None:
    try:
        cfgmod.write_private(
            state_path(),
            json.dumps(state, indent=2, ensure_ascii=False).encode("utf-8"),
        )
    except OSError:
        pass  # cache de atualização nunca pode quebrar o programa


def automatic_check_due(now: float | None = None,
                        state: dict | None = None) -> bool:
    state = load_state() if state is None else state
    last = state.get("last_check_at") or 0
    try:
        last = float(last)
    except (TypeError, ValueError):
        last = 0
    return (now if now is not None else time.time()) - last \
        >= CHECK_INTERVAL_SECONDS


def record_check(now: float | None = None) -> None:
    state = load_state()
    state["last_check_at"] = now if now is not None else time.time()
    save_state(state)


def dismissed_version(state: dict | None = None) -> str:
    state = load_state() if state is None else state
    return str(state.get("dismissed_version") or "")


def dismiss_version(version: str) -> None:
    state = load_state()
    state["dismissed_version"] = version
    save_state(state)


def check_automatic(enabled: bool = True, fetch=None, fetch_refs=None,
                    current: str = __version__,
                    now: float | None = None) -> UpdateInfo | None:
    """Verificação automática: no máximo 1×/dia, silenciosa em erro.

    Retorna o UpdateInfo só quando há versão nova não dispensada;
    nos demais casos (desligado, ainda não é hora, já é a mais
    recente, dispensada, sem rede) retorna None.
    """
    if not enabled:
        return None
    state = load_state()
    if not automatic_check_due(now=now, state=state):
        return None
    record_check(now=now)
    try:
        info = check_for_update(
            current=current, fetch=fetch, fetch_refs=fetch_refs)
    except UpdateError:
        return None
    if not info.available:
        return None
    if dismissed_version(state) == info.latest:
        return None
    return info
