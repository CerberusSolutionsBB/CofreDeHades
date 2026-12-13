"""Configuração local e caminhos do Cofre de Hades.

- config:   ~/.config/cofre-de-hades/config.json  (0600, contém api_hash)
- sessão:   ~/.config/cofre-de-hades/telegram.session (0600)
- dados:    ~/.local/share/cofre-de-hades/ (índice criptografado, temporários)
- cache:    ~/.local/share/cofre-de-hades/cache-files (arquivos baixados;
            interno, separado do ponto de montagem para não haver recursão
            nem colisão de nome no Mac, onde o sistema de arquivos costuma
            ignorar maiúsculas/minúsculas)
- montagem: pasta virtual onde o usuário vê e abre os arquivos —
            ~/cofre-de-hades no Linux e ~/CofreDeHades no Mac (nome da
            primeira versão, a pedido de Luiz na v0.3.1)
- antiga:   ~/CofreDeHades (pasta sincronizada das v0.1/v0.2). No Linux
            ela é copiada para o cache interno e fica intacta como
            cópia de segurança. No Mac ela é o próprio ponto de
            montagem padrão: ao montar, o conteúdo é copiado para o
            cache interno e a pasta antiga é renomeada para
            ~/CofreDeHades-copia-antiga (nada é apagado), liberando o
            nome para a pasta virtual.
"""

from __future__ import annotations

import json
import os
import platform
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_DIR_NAME = "cofre-de-hades"
DEFAULT_SYNC_DIR = "~/CofreDeHades"
# Pasta virtual montada (FUSE no Linux, macFUSE no Mac), dentro da home:
# no Linux ~/cofre-de-hades; no Mac ~/CofreDeHades, como na primeira
# versão (correção de Luiz na v0.3.1).
DEFAULT_MOUNT_DIR_LINUX = "~/cofre-de-hades"
DEFAULT_MOUNT_DIR_MAC = "~/CofreDeHades"


def default_mount_dir(system: str | None = None) -> str:
    """Ponto de montagem padrão conforme o sistema operacional."""
    if (system or platform.system()) == "Darwin":
        return DEFAULT_MOUNT_DIR_MAC
    return DEFAULT_MOUNT_DIR_LINUX


DEFAULT_MOUNT_DIR = default_mount_dir()
# Partes menores para abertura rápida/download sob demanda (seção 17 do
# desenho): um arquivo grande vira várias mensagens de 32 MiB.
DEFAULT_PART_SIZE = 32 * 1024 * 1024
# Padrão da v0.1; config antiga com esse valor é migrada para o novo padrão.
OLD_DEFAULT_PART_SIZE = 1_800_000_000
# Cache local padrão: 10 GiB de arquivos materializados neste computador.
DEFAULT_CACHE_LIMIT = 10 * 1024 * 1024 * 1024

_SIZE_UNITS = {
    "b": 1,
    "kb": 1000, "mb": 1000**2, "gb": 1000**3, "tb": 1000**4,
    "kib": 1024, "mib": 1024**2, "gib": 1024**3, "tib": 1024**4,
    "k": 1024, "m": 1024**2, "g": 1024**3, "t": 1024**4,
}


def parse_size(text: str) -> int:
    """Converte '10GB', '500MB', '32MiB', '1,5GB' ou bytes puros em bytes."""
    match = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*([a-zA-Z]{0,3})\s*", text or "")
    if not match:
        raise ValueError(f"tamanho inválido: {text!r} (ex.: 10GB, 500MB, 32MiB)")
    value = float(match.group(1).replace(",", "."))
    unit = match.group(2).lower()
    if unit not in _SIZE_UNITS:
        raise ValueError(f"unidade desconhecida em {text!r} (use KB/MB/GB ou KiB/MiB/GiB)")
    result = int(value * _SIZE_UNITS[unit])
    if result <= 0:
        raise ValueError("o tamanho precisa ser maior que zero")
    return result


def format_size(num_bytes: int) -> str:
    """Formata bytes de forma legível (ex.: 10,0 GiB, 500 MB, 32 MiB)."""
    value = float(num_bytes)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}".replace(".", ",")
        value /= 1024
    return f"{value:.1f} TiB"


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_DIR_NAME


def data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(
        Path.home() / ".local" / "share"
    )
    return Path(base) / APP_DIR_NAME


def ensure_private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    try:
        path.chmod(0o700)
    except OSError:
        pass
    return path


def write_private(path: Path, data: bytes) -> None:
    """Escreve com permissão 0600, de forma atômica."""
    ensure_private_dir(path.parent)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)
    os.replace(tmp, path)
    try:
        path.chmod(0o600)
    except OSError:
        pass


@dataclass
class Config:
    api_id: int | None = None
    api_hash: str | None = None
    sync_dir: str = DEFAULT_SYNC_DIR
    device_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    account_id: int | None = None
    group_id: int | None = None
    system_topic_id: int | None = None
    part_size: int = DEFAULT_PART_SIZE
    cache_limit_bytes: int = DEFAULT_CACHE_LIMIT
    mount_dir: str = field(default_factory=default_mount_dir)
    # Pasta interna onde os arquivos baixados (cache) ficam de verdade.
    # Vazio = padrão em data_dir()/cache-files.
    cache_dir: str = ""
    # Verificação automática de atualização (1×/dia, só avisa;
    # baixar/instalar continua manual). `hades config update-check off`
    # desliga; `hades update` verifica na hora mesmo desligado.
    update_check_enabled: bool = True

    @property
    def sync_path(self) -> Path:
        return Path(self.sync_dir).expanduser()

    @property
    def mount_path(self) -> Path:
        return Path(self.mount_dir).expanduser()

    @property
    def cache_path(self) -> Path:
        if self.cache_dir:
            return Path(self.cache_dir).expanduser()
        return data_dir() / "cache-files"

    @property
    def has_api_credentials(self) -> bool:
        return bool(self.api_id and self.api_hash)


def config_path() -> Path:
    return config_dir() / "config.json"


def session_base() -> Path:
    """Base da sessão do Telethon (ele acrescenta .session)."""
    return config_dir() / "telegram"


def index_path() -> Path:
    return data_dir() / "index.enc"


def status_path() -> Path:
    return data_dir() / "status.json"


def load_config() -> Config:
    path = config_path()
    if not path.exists():
        return Config()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return Config()
    known = {f for f in Config.__dataclass_fields__}
    cfg = Config(**{k: v for k, v in raw.items() if k in known})
    # Migração v0.1 -> v0.2: parte gigante antiga vira o novo padrão de
    # 32 MiB (valor personalizado diferente é respeitado) e o limite de
    # cache ganha o padrão de 10 GiB se ainda não existir.
    if cfg.part_size == OLD_DEFAULT_PART_SIZE:
        cfg.part_size = DEFAULT_PART_SIZE
    if not cfg.cache_limit_bytes or cfg.cache_limit_bytes <= 0:
        cfg.cache_limit_bytes = DEFAULT_CACHE_LIMIT
    # Migração v0.3.0 -> v0.3.1 no Mac: o padrão salvo era
    # ~/cofre-de-hades; Luiz pediu de volta o nome da primeira versão.
    # Caminho personalizado diferente do antigo padrão é respeitado.
    if platform.system() == "Darwin" and \
            cfg.mount_dir == DEFAULT_MOUNT_DIR_LINUX:
        cfg.mount_dir = DEFAULT_MOUNT_DIR_MAC
    return cfg


def save_config(cfg: Config) -> None:
    data = json.dumps(asdict(cfg), indent=2, ensure_ascii=False).encode("utf-8")
    write_private(config_path(), data)


def protect_session_files() -> None:
    """Garante 0600 nos arquivos de sessão criados pelo Telethon."""
    for path in config_dir().glob("telegram.session*"):
        try:
            path.chmod(0o600)
        except OSError:
            pass


def delete_session_files() -> int:
    removed = 0
    for path in config_dir().glob("telegram.session*"):
        try:
            path.unlink()
            removed += 1
        except OSError:
            pass
    return removed
