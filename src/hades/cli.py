"""Interface de linha de comando do Cofre de Hades (v1.0.0).

Fluxo da primeira execução:
1. pede api_id/api_hash uma única vez (criados em my.telegram.org);
2. login por QR code lido pelo app do Telegram no celular;
3. confirma que a conta é a dedicada antes de criar qualquer coisa;
4. cria/reutiliza o supergrupo privado com tópicos e o tópico _sistema;
5. cria ou desbloqueia o cofre criptografado (senha + kit de recuperação);
6. sincroniza e fica vigiando mudanças.

Arquivos remotos NÃO são baixados automaticamente: ficam "só na nuvem"
até serem pedidos (`hades get`/`open`/`pin`/`browse`, interface gráfica
`hades gui` ou abrir na pasta montada — `~/cofre-de-hades` no Linux,
`~/CofreDeHades` no Mac), dentro de um cache local interno com limite
(padrão 10 GiB, LRU), separado do ponto de montagem. A pasta antiga
~/CofreDeHades é copiada para o cache interno na migração; no Mac,
onde ela é o ponto de montagem, é renomeada para
~/CofreDeHades-copia-antiga (nada é apagado).
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import io
import os
import platform
import re
import subprocess
import sys
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from . import __version__, config as cfgmod, crypto, envelope, scanner, store, updater
from .engine import Engine


def log(message: str) -> None:
    stamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{stamp}] {message}", flush=True)


def ask_yes_no(question: str, default: bool = False) -> bool:
    suffix = "[S/n]" if default else "[s/N]"
    answer = input(f"{question} {suffix} ").strip().lower()
    if not answer:
        return default
    return answer in ("s", "sim", "y", "yes")


# ---------- credenciais de aplicativo ----------


def prompt_api_credentials(cfg: cfgmod.Config) -> bool:
    print(
        """
Primeira execução: o Cofre de Hades precisa, uma única vez, das
credenciais de aplicativo do Telegram. O QR code substitui telefone e
código de login, mas o Telegram exige que todo programa se identifique
com um api_id/api_hash próprios. Para criar os seus:

  1. Abra https://my.telegram.org no navegador.
  2. Entre com o número da sua CONTA DEDICADA (a que vai guardar os
     arquivos) — o código chega no app do Telegram dessa conta.
  3. Clique em "API development tools".
  4. Crie um aplicativo qualquer (nome: Cofre de Hades; plataforma:
     Desktop) e copie o "App api_id" e o "App api_hash".

Cole os dois aqui. Eles ficam salvos só neste computador, em
~/.config/cofre-de-hades/config.json, com permissão restrita.
Nunca envie esses dados (nem códigos ou senhas) por chat para ninguém.
"""
    )
    api_id = input("api_id: ").strip()
    api_hash = input("api_hash: ").strip()
    if not api_id.isdigit() or len(api_hash) < 16:
        print("api_id deve ser só números e api_hash é um código longo. "
              "Confira e rode `hades` de novo.")
        return False
    cfg.api_id = int(api_id)
    cfg.api_hash = api_hash
    cfgmod.save_config(cfg)
    print("Credenciais salvas neste computador.\n")
    return True


# ---------- login por QR ----------


def print_qr(url: str) -> None:
    import qrcode

    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    buffer = io.StringIO()
    qr.print_ascii(out=buffer, invert=True)
    print(buffer.getvalue())
    print(f"URL do QR (não compartilhe): {url}\n")


async def qr_login_flow(client) -> bool:
    from telethon.errors import SessionPasswordNeededError

    print(
        "Login por QR code:\n"
        "  1. Abra o Telegram no celular com a CONTA DEDICADA ativa\n"
        "     (se tiver mais de uma conta no app, troque para ela antes).\n"
        "  2. Vá em Configurações > Dispositivos > Conectar dispositivo.\n"
        "  3. Aponte a câmera para o QR code abaixo.\n"
    )
    for _attempt in range(10):
        qr = await client.qr_login()
        print_qr(qr.url)
        try:
            await qr.wait()
            return True
        except asyncio.TimeoutError:
            print("QR code expirou; gerando outro…\n")
            continue
        except SessionPasswordNeededError:
            print("A conta tem verificação em duas etapas.")
            password = getpass.getpass(
                "Senha de verificação em duas etapas do Telegram: "
            )
            await client.sign_in(password=password)
            return True
    print("Não consegui concluir o login por QR. Rode `hades` de novo.")
    return False


# ---------- cofre ----------


async def find_vault_header(gateway) -> dict | None:
    header = None
    for msg in await gateway.list_system_messages(0):
        decoded = envelope.decode_vault_header(msg.text or "")
        if decoded:
            header = decoded  # fica o mais recente
    return header


async def create_vault(gateway) -> bytes | None:
    print(
        "\nCriando o cofre criptografado. Tudo que subir para o Telegram "
        "vai criptografado com uma chave protegida por esta senha.\n"
        "ATENÇÃO: sem a senha e sem o kit de recuperação, ninguém — nem o "
        "Telegram — consegue recuperar os arquivos. Guarde os dois bem.\n"
    )
    while True:
        password = getpass.getpass("Senha do cofre (mínimo 10 caracteres): ")
        if len(password) < 10:
            print("Senha curta demais; use pelo menos 10 caracteres.")
            continue
        confirm = getpass.getpass("Repita a senha do cofre: ")
        if password != confirm:
            print("As senhas não conferem; tente de novo.")
            continue
        break
    header, master_key, kit = crypto.create_vault(password)
    print(
        "\n================ KIT DE RECUPERAÇÃO ================\n"
        f"{kit}\n"
        "====================================================\n"
        "Guarde este código fora deste computador (papel, gerenciador de\n"
        "senhas). Ele abre o cofre se você esquecer a senha. Ele NÃO será\n"
        "mostrado de novo.\n"
    )
    typed = input("Digite GUARDEI para confirmar que guardou o kit: ").strip()
    if typed != "GUARDEI":
        print("Sem confirmar a guarda do kit, nada foi criado nem enviado.")
        return None
    msg_id = await gateway.publish_system_text(
        envelope.encode_vault_header(header)
    )
    await gateway.pin_message(msg_id)
    log("cofre criado e cabeçalho publicado no _sistema")
    return master_key


async def unlock_vault(header: dict) -> bytes | None:
    for _attempt in range(3):
        password = getpass.getpass(
            "Senha do cofre (Enter para usar o kit de recuperação): "
        )
        if not password:
            kit = input("Kit de recuperação: ").strip()
            try:
                return crypto.unlock_with_recovery(header, kit)
            except crypto.VaultUnlockError:
                print("Kit de recuperação não abriu o cofre.")
                continue
        try:
            return crypto.unlock_with_password(header, password)
        except crypto.VaultUnlockError:
            print("Senha incorreta.")
    print("Não consegui abrir o cofre.")
    return None


# ---------- execução principal ----------
# ---------- sessão / motor ----------

STATE_LABELS = {
    "cloud": "só na nuvem",
    "cached": "em cache",
    "pinned": "fixado",
    "dirty": "sujo/pendente",
    "dir": "pasta",
}


def log_err(message: str) -> None:
    stamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{stamp}] {message}", file=sys.stderr, flush=True)


def normalize_rel_path(raw: str, sync_dir: Path) -> str:
    """Aceita caminho relativo ao cofre ou absoluto dentro da pasta."""
    text = (raw or "").strip()
    if not text:
        return ""
    candidate = Path(text).expanduser()
    if candidate.is_absolute():
        try:
            text = candidate.resolve().relative_to(sync_dir.resolve()).as_posix()
        except ValueError:
            raise ValueError(
                f"caminho fora da pasta do cofre ({sync_dir}): {raw}"
            ) from None
    text = text.strip("/")
    if text in (".", ""):
        return ""
    parts = text.split("/")
    if any(part in ("..", "") for part in parts):
        raise ValueError(f"caminho inválido: {raw}")
    return text


def open_with_default_app(path: Path) -> None:
    if platform.system() == "Darwin":
        command = ["open", str(path)]
    else:
        command = ["xdg-open", str(path)]
    subprocess.Popen(
        command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def reveal_in_file_manager(path: Path) -> None:
    """Abre o gerenciador de arquivos do sistema mostrando o item."""
    if platform.system() == "Darwin":
        command = ["open", "-R", str(path)]
    elif platform.system() == "Windows":
        command = ["explorer", "/select," + str(path)]
    else:
        # No Linux não há padrão único para "selecionar o arquivo";
        # abrir a pasta dele já mostra onde ele está.
        command = ["xdg-open", str(path.parent)]
    subprocess.Popen(
        command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def record_status(engine: Engine, cfg: cfgmod.Config, sync_dir: Path,
                  stats: dict) -> None:
    state = engine.state
    store.save_status(
        {
            "last_sync": datetime.now().isoformat(timespec="seconds"),
            "sync_dir": str(sync_dir),
            "group_id": cfg.group_id,
            "files_known": len(
                [f for f in state.get("files", {}).values()
                 if not f.get("deleted")]
            ),
            "cache": engine.cache_info(),
            "last_stats": stats,
        }
    )


def prepare_cache_dir(cfg: cfgmod.Config, say) -> Path:
    """Cache interno dos arquivos baixados, separado da montagem.

    Migração v0.2 -> v0.3 sem perder dados: se o cache interno ainda
    não existe e a pasta antiga ~/CofreDeHades tem arquivos, eles são
    COPIADOS (a pasta antiga fica intacta como cópia de segurança).
    """
    import shutil

    cache_dir = cfg.cache_path
    legacy = cfg.sync_path
    if not cache_dir.exists() and legacy.is_dir() and \
            cache_dir.resolve() != legacy.resolve():
        has_files = any(p.is_file() for p in legacy.rglob("*"))
        if has_files:
            say(
                f"copiando arquivos de {legacy} para o cache interno "
                f"({cache_dir}); a pasta antiga fica intacta como "
                "cópia de segurança"
            )
            shutil.copytree(legacy, cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


class IncorrectVaultPassword(RuntimeError):
    """A senha informada não desbloqueou o cofre."""


@asynccontextmanager
async def open_engine(args: argparse.Namespace, quiet: bool = False,
                      vault_password: str | None = None,
                      interactive: bool = True, access=None):
    """Login (QR se preciso) + cofre aberto + sincronização de metadados.

    A sincronização inicial envia alterações locais e registra arquivos
    remotos como só-na-nuvem, sem baixar conteúdo automaticamente.
    Com interactive=False (GUI/montagem), nada é perguntado no terminal:
    a GUI usa o assistente de acesso e a montagem recebe uma senha.
    """
    from telethon import TelegramClient

    from .telegram_gateway import TelegramGateway

    say = log_err if quiet else log
    cfgmod.ensure_private_dir(cfgmod.config_dir())
    cfgmod.ensure_private_dir(cfgmod.data_dir())
    cfg = cfgmod.load_config()
    if getattr(args, "sync_dir", None):
        cfg.cache_dir = args.sync_dir
    if access and (access.edit_credentials or not cfg.has_api_credentials):
        await access.credentials(cfg)
    elif not cfg.has_api_credentials:
        if not interactive:
            raise RuntimeError(
                "Primeira configuração pendente: rode `hades` no "
                "terminal uma vez para criar as credenciais, ler o QR "
                "code e definir a senha do cofre."
            )
        if not prompt_api_credentials(cfg):
            raise SystemExit(2)
    sync_dir = prepare_cache_dir(cfg, say)

    client = TelegramClient(
        str(cfgmod.session_base()),
        cfg.api_id,
        cfg.api_hash,
        device_model="Cofre de Hades",
        system_version=platform.system(),
        app_version=__version__,
    )
    try:
        await asyncio.wait_for(client.connect(), timeout=45)
        cfgmod.protect_session_files()
        if not await client.is_user_authorized():
            if access:
                await access.authorize(client)
            elif not interactive:
                raise RuntimeError(
                    "Login pendente: rode `hades` no terminal para ler "
                    "o QR code com a conta dedicada."
                )
            elif not await qr_login_flow(client):
                raise SystemExit(2)
            cfgmod.protect_session_files()
        me = await client.get_me()
        gateway = TelegramGateway(client, log=say)
        name = " ".join(
            part for part in [me.first_name, me.last_name] if part
        ) or "(sem nome)"
        username = f"@{me.username}" if me.username else "(sem @username)"
        say(f"conta conectada: {name} {username}")
        if access and cfg.group_id:
            previous = await gateway.find_group()
            if previous is None or int(previous.id) != cfg.group_id:
                await access.change_account(client)
        if cfg.account_id != me.id:
            if access:
                await access.confirm(client, name, username)
            else:
                if not interactive:
                    raise RuntimeError(
                        "Confirmação da conta dedicada pendente: rode "
                        "`hades` no terminal uma vez."
                    )
                print(
                    "Antes de criar qualquer coisa, confirme: esta é a conta "
                    "DEDICADA ao Cofre de Hades (não a sua conta pessoal)?"
                )
                if not ask_yes_no("É a conta dedicada?"):
                    print(
                        "Nada foi criado. Troque para a conta dedicada no app "
                        "do Telegram do celular e rode `hades` de novo."
                    )
                    if ask_yes_no("Apagar a sessão local deste login agora?"):
                        removed = cfgmod.delete_session_files()
                        print(f"sessão local apagada ({removed} arquivo(s)).")
                    raise SystemExit(2)
            cfg.account_id = me.id
            cfgmod.save_config(cfg)

        group = gateway.group or await gateway.ensure_group()
        system_topic_id = await gateway.ensure_system_topic()
        cfg.group_id = int(group.id)
        cfg.system_topic_id = int(system_topic_id)
        cfgmod.save_config(cfg)
        say(f"grupo '{group.title}' pronto; tópico _sistema ativo")

        header = await find_vault_header(gateway)
        vault_is_new = header is None
        if access:
            if vault_is_new:
                if cfgmod.index_path().exists():
                    raise RuntimeError("O cofre anterior não foi encontrado. Confira a conta e a conexão.")
                local_files = scanner.scan(sync_dir, log=say)
                if local_files:
                    await access.ask("import", count=len(local_files))
                master_key = await access.create(gateway)
            else:
                master_key = await access.unlock(header)
        elif vault_is_new:
            if not interactive:
                raise RuntimeError(
                    "O cofre ainda não foi criado: rode `hades` no "
                    "terminal para definir a senha e guardar o kit de "
                    "recuperação."
                )
            master_key = await create_vault(gateway)
            if master_key is None:
                raise SystemExit(2)
        elif vault_password is not None:
            try:
                master_key = crypto.unlock_with_password(
                    header, vault_password
                )
            except crypto.VaultUnlockError:
                raise IncorrectVaultPassword(
                    "Senha do cofre incorreta. Confira e tente de novo."
                ) from None
            say("cofre aberto")
        else:
            master_key = await unlock_vault(header)
            if master_key is None:
                raise SystemExit(2)
            say("cofre aberto")

        state = None
        try:
            state = store.load_index(master_key)
        except crypto.IntegrityError:
            say("índice local ilegível; reconstruindo a partir do Telegram")
            state = None
        if state is None:
            state = store.empty_state(cfg.device_id)
        state["group_id"] = cfg.group_id
        state["system_topic_id"] = cfg.system_topic_id

        engine = Engine(
            gateway=gateway,
            sync_dir=sync_dir,
            state=state,
            master_key=master_key,
            device_id=cfg.device_id,
            part_size=cfg.part_size,
            cache_limit=cfg.cache_limit_bytes,
            tmp_dir=cfgmod.data_dir() / "tmp",
            log=say,
            save_state=lambda s: store.save_index(s, master_key),
        )
        engine.account_name = name
        engine.account_id = me.id
        if not vault_is_new and not state.get("files"):
            await engine.rebuild_from_remote()

        if vault_is_new and not access and getattr(args, "command", None) in (None, "run"):
            local = scanner.scan(sync_dir, log=say)
            if local:
                total = sum(f.size for f in local.values())
                print(
                    f"A pasta {sync_dir} já tem {len(local)} arquivo(s) "
                    f"({total / 1024 / 1024:.1f} MB), que serão "
                    "criptografados e enviados na primeira sincronização."
                )
                if not ask_yes_no("Enviar agora?", default=True):
                    print("Nada foi enviado. Rode `hades` quando quiser.")
                    raise SystemExit(0)

        stats = await engine.sync_once()
        record_status(engine, cfg, sync_dir, stats)
        yield engine, cfg, sync_dir, stats
    finally:
        if client.is_connected():
            await client.disconnect()
        cfgmod.protect_session_files()


def stats_line(stats: dict) -> str:
    return (
        f"{stats['uploaded']} enviado(s), {stats['downloaded']} "
        f"baixado(s), {stats['deleted']} apagado(s), "
        f"{stats['conflicts']} conflito(s), "
        f"{stats.get('evicted', 0)} despejado(s) do cache"
    )


async def run_async(args: argparse.Namespace) -> int:
    from .watcher import FolderWatcher

    try:
        async with open_engine(args) as (engine, cfg, sync_dir, stats):
            log(f"sincronizando {sync_dir} …")
            log(f"sincronização inicial concluída: {stats_line(stats)}")
            info = engine.cache_info()
            log(
                f"cache local: {cfgmod.format_size(info['usage'])} de "
                f"{cfgmod.format_size(info['limit'])}; "
                f"{info['counts']['cloud']} arquivo(s) só na nuvem "
                "(use `hades ls` e `hades get <caminho>` para baixar)"
            )
            if args.once:
                return 0
            watcher = FolderWatcher(sync_dir, asyncio.get_running_loop())
            watcher.start()
            log("vigiando a pasta e o Telegram. Ctrl+C para encerrar.")
            try:
                while True:
                    try:
                        await asyncio.wait_for(
                            watcher.changed.wait(), timeout=args.poll
                        )
                        await asyncio.sleep(2)
                        watcher.changed.clear()
                    except asyncio.TimeoutError:
                        pass
                    stats = await engine.sync_once()
                    if any(stats.values()):
                        record_status(engine, cfg, sync_dir, stats)
                        log(f"sincronizado: {stats_line(stats)}")
            finally:
                watcher.stop()
    except KeyboardInterrupt:
        log("encerrando…")
        return 0
    return 0


# ---------- comandos de arquivos sob demanda ----------


def print_entries(entries: list[dict], folder: str) -> None:
    print(f"\nCofre de Hades — /{folder}" if folder else "\nCofre de Hades — /")
    if not entries:
        print("  (vazio)")
        return
    for i, entry in enumerate(entries, 1):
        size = cfgmod.format_size(entry["size"])
        if entry["is_dir"]:
            print(f"  {i:>3}. [pasta]        {entry['name']}/"
                  f"  ({entry['count']} arquivo(s), {size})")
        else:
            label = STATE_LABELS.get(entry["state"], entry["state"])
            print(f"  {i:>3}. [{label:<12}] {entry['name']}  ({size})")


def print_cache_info(engine: Engine) -> None:
    info = engine.cache_info()
    counts = info["counts"]
    print("Cache local do Cofre de Hades")
    print(f"  limite             : {cfgmod.format_size(info['limit'])}")
    print(f"  em uso             : {cfgmod.format_size(info['usage'])}")
    print(f"  fixado             : {cfgmod.format_size(info['pinned_bytes'])}"
          f" ({counts['pinned']} arquivo(s))")
    print(f"  em cache           : {counts['cached']} arquivo(s)")
    print(f"  sujo/pendente      : {counts['dirty']} arquivo(s)")
    print(f"  só na nuvem        : {counts['cloud']} arquivo(s)")
    print("  despejar libera espaço sem apagar do cofre: "
          "`hades evict <caminho>`")


def parse_browse_input(text: str) -> tuple[str, int | None]:
    """Interpreta a entrada do navegador: número, o2, f3, d1, v, r, s."""
    text = text.strip().lower()
    if text in ("s", "sair", "q"):
        return ("quit", None)
    if text in ("v", "voltar", ".."):
        return ("back", None)
    if text in ("r", "atualizar"):
        return ("refresh", None)
    if text in ("/", "raiz"):
        return ("root", None)
    match = re.fullmatch(r"([aofd])?\s*(\d+)", text)
    if match:
        action = {"a": "open", "o": "open", "f": "pin", "d": "evict"}.get(
            match.group(1) or "", "select"
        )
        return (action, int(match.group(2)))
    return ("invalid", None)


async def browse_loop(engine: Engine) -> int:
    folder = ""
    print(
        "\nNavegador do cofre. Número entra na pasta ou baixa o arquivo; "
        "o<número> baixa e abre; f<número> fixa/desafixa; "
        "d<número> despeja do cache; v volta; r atualiza; s sai."
    )
    while True:
        entries = engine.list_entries(folder)
        print_entries(entries, folder)
        info = engine.cache_info()
        print(
            f"  cache: {cfgmod.format_size(info['usage'])} de "
            f"{cfgmod.format_size(info['limit'])}"
        )
        try:
            raw = input("Escolha: ")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        action, number = parse_browse_input(raw)
        if action == "quit":
            return 0
        if action == "root":
            folder = ""
            continue
        if action == "back":
            folder = folder.rsplit("/", 1)[0] if "/" in folder else ""
            continue
        if action == "refresh":
            stats = await engine.sync_once()
            log(f"atualizado: {stats_line(stats)}")
            continue
        if action == "invalid" or number is None or not (
            1 <= number <= len(entries)
        ):
            print("Não entendi. Use um número da lista, o2, f3, d1, v, r ou s.")
            continue
        entry = entries[number - 1]
        try:
            if entry["is_dir"]:
                if action == "pin":
                    await engine.pin(entry["path"])
                elif action == "evict":
                    engine.evict(entry["path"])
                else:
                    folder = entry["path"]
                continue
            if action == "pin":
                if entry["state"] == "pinned":
                    engine.unpin(entry["path"])
                else:
                    await engine.pin(entry["path"])
            elif action == "evict":
                engine.evict(entry["path"])
            elif action == "open":
                path = await engine.materialize(entry["path"])
                print(f"em cache: {path}")
                open_with_default_app(path)
            else:  # select = baixar para o cache
                path = await engine.materialize(entry["path"])
                print(f"em cache: {path}")
        except crypto.VaultError as exc:
            print(f"erro: {exc}")


async def connected_cmd(args: argparse.Namespace) -> int:
    quiet = args.command in ("ls", "cache")
    try:
        async with open_engine(args, quiet=quiet) as (engine, cfg, sync_dir, _):
            if args.command == "ls":
                folder = normalize_rel_path(args.folder or "", sync_dir)
                print_entries(engine.list_entries(folder), folder)
                return 0
            if args.command == "cache":
                print_cache_info(engine)
                return 0
            if args.command == "browse":
                return await browse_loop(engine)
            path = normalize_rel_path(args.path, sync_dir)
            if not path:
                print("informe o caminho do arquivo dentro do cofre")
                return 2
            if args.command == "get":
                dest = await engine.materialize(path)
                print(f"em cache: {dest}")
            elif args.command == "open":
                dest = await engine.materialize(path)
                print(f"em cache: {dest}")
                if not args.no_open:
                    open_with_default_app(dest)
            elif args.command == "pin":
                await engine.pin(path)
            elif args.command == "unpin":
                engine.unpin(path)
            elif args.command == "evict":
                engine.evict(path)
            record_status(engine, cfg, sync_dir, {})
            return 0
    except (crypto.VaultError, ValueError) as exc:
        print(f"erro: {exc}")
        return 2
    except KeyboardInterrupt:
        print("\nencerrando…")
        return 0


def _same_path(a: Path, b: Path, system: str | None = None) -> bool:
    """Mesma pasta? No Mac o sistema de arquivos ignora maiúsculas."""
    if (system or platform.system()) == "Darwin":
        return str(a).casefold() == str(b).casefold()
    return a == b


def _copy_missing_tree(source: Path, dest: Path) -> int:
    """Copia o que falta de source para dest, sem apagar nem sobrescrever
    arquivo diferente já presente no destino. Retorna quantos copiou."""
    import shutil

    copied = 0
    for item in sorted(source.rglob("*")):
        rel = item.relative_to(source)
        target = dest / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif item.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copy2(item, target)
                copied += 1
    return copied


def prepare_mount_point(cfg: cfgmod.Config, mount_point: Path,
                        say=print) -> str | None:
    """Deixa o ponto de montagem pronto sem perder dados.

    Retorna None se pode montar; senão, a mensagem de erro em português.

    Caso especial do Mac (v0.3.1): o ponto padrão ~/CofreDeHades é a
    pasta sincronizada antiga das v0.1/v0.2. Se ela tem arquivos, o
    conteúdo é copiado para o cache interno e a pasta antiga é
    RENOMEADA para ~/CofreDeHades-copia-antiga (com sufixo se já
    existir) — nada é apagado — liberando o nome para a pasta virtual.
    Se a cópia falhar, nada é renomeado e a montagem não acontece.
    """
    if _same_path(mount_point.resolve(), cfg.cache_path.resolve()):
        return "erro: o ponto de montagem não pode ser o cache interno"
    if str(mount_point).startswith("/home/") and \
            mount_point.parent == Path("/home") and \
            not mount_point.exists():
        return (
            f"Para montar em {mount_point}, crie a pasta uma vez com "
            "permissão de administrador:\n"
            f"  sudo mkdir -p {mount_point}\n"
            f"  sudo chown \"$USER\" {mount_point}\n"
            "Depois rode `hades mount` de novo. O padrão "
            f"{cfgmod.default_mount_dir()} não precisa disso."
        )
    if mount_point.exists() and not mount_point.is_dir():
        return f"erro: {mount_point} existe e não é uma pasta."
    if mount_point.is_dir() and any(mount_point.iterdir()):
        legacy = cfg.sync_path
        if not _same_path(mount_point.resolve(), legacy.resolve()):
            return (
                f"erro: {mount_point} não está vazia. Escolha uma pasta "
                "vazia para montar (o conteúdo do cofre aparece nela)."
            )
        # Pasta antiga no lugar da montagem (Mac): migrar com segurança.
        cache_dir = cfg.cache_path
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            copied = _copy_missing_tree(mount_point, cache_dir)
        except OSError as exc:
            return (
                f"erro: não consegui copiar {mount_point} para o cache "
                f"interno ({exc}). Nada foi alterado nem montado."
            )
        backup = mount_point.with_name(mount_point.name + "-copia-antiga")
        suffix = 2
        while backup.exists():
            backup = mount_point.with_name(
                f"{mount_point.name}-copia-antiga-{suffix}")
            suffix += 1
        try:
            mount_point.rename(backup)
        except OSError as exc:
            return (
                f"erro: copiei os arquivos para o cache interno, mas não "
                f"consegui renomear {mount_point} ({exc}). Nada foi "
                "apagado; renomeie a pasta antiga manualmente e rode "
                "`hades mount` de novo."
            )
        say(
            f"A pasta antiga {mount_point} tinha arquivos da versão "
            f"anterior: copiei {copied} arquivo(s) para o cache interno "
            f"e renomeei a pasta antiga para {backup} (nada foi "
            "apagado). Agora o nome fica livre para a pasta do cofre."
        )
    mount_point.mkdir(parents=True, exist_ok=True)
    return None


def mount_cmd(args: argparse.Namespace) -> int:
    """Monta a pasta do cofre (Linux FUSE / Mac macFUSE) e fica ativo."""
    import threading

    from .vfs import fuse_unavailable_reason, mount_vault

    unavailable = fuse_unavailable_reason()
    if unavailable:
        print(unavailable)
        return 2
    cfg = cfgmod.load_config()
    mount_point = (
        Path(args.path).expanduser() if getattr(args, "path", None)
        else cfg.mount_path
    )
    problem = prepare_mount_point(cfg, mount_point)
    if problem:
        print(problem)
        return 2

    password = getpass.getpass("Senha do cofre: ")
    loop = asyncio.new_event_loop()
    ready: dict = {}
    error: list[BaseException] = []

    def loop_thread() -> None:
        asyncio.set_event_loop(loop)

        async def enter() -> None:
            context = open_engine(
                args, vault_password=password, interactive=False
            )
            engine, _cfg, _sync, _stats = await context.__aenter__()
            ready["context"] = context
            ready["engine"] = engine

        try:
            loop.run_until_complete(enter())
        except BaseException as exc:  # noqa: BLE001 - reportado ao usuário
            error.append(exc)
            return
        loop.run_forever()

    thread = threading.Thread(target=loop_thread, daemon=True)
    thread.start()
    thread.join(timeout=120)
    if error:
        print(f"erro: {error[0]}")
        return 2
    if "engine" not in ready:
        print("erro: demorou demais para conectar; tente de novo")
        return 2

    def run_async(coro):
        future = asyncio.run_coroutine_threadsafe(coro, loop)
        return future.result()

    engine = ready["engine"]
    print(
        f"Cofre de Hades montado em {mount_point}\n"
        "Abra essa pasta no gerenciador de arquivos (no Mac, ela "
        "aparece no Finder). Arquivos baixam só quando você abre.\n"
        "Para desmontar: Ctrl+C aqui ou `hades umount` em outro terminal."
    )
    try:
        mount_vault(engine, run_async, mount_point)
    except RuntimeError as exc:
        print(f"erro: {exc}")
        return 2
    except KeyboardInterrupt:
        pass
    finally:
        try:
            future = asyncio.run_coroutine_threadsafe(
                ready["context"].__aexit__(None, None, None), loop
            )
            future.result(timeout=30)
        except Exception:
            pass
        loop.call_soon_threadsafe(loop.stop)
    print("pasta desmontada.")
    return 0


def umount_cmd(args: argparse.Namespace) -> int:
    cfg = cfgmod.load_config()
    mount_point = (
        Path(args.path).expanduser() if getattr(args, "path", None)
        else cfg.mount_path
    )
    if platform.system() == "Darwin":
        command = ["umount", str(mount_point)]
    else:
        command = ["fusermount3", "-u", str(mount_point)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0 and platform.system() != "Darwin":
        result = subprocess.run(
            ["fusermount", "-u", str(mount_point)],
            capture_output=True, text=True,
        )
    if result.returncode == 0:
        print(f"desmontado: {mount_point}")
        return 0
    print(
        f"não consegui desmontar {mount_point}. "
        "Feche programas usando arquivos de lá e tente de novo, "
        "ou aperte Ctrl+C no terminal do `hades mount`."
    )
    return 2


def autostart_cmd() -> int:
    from . import desktop

    if platform.system() == "Darwin":
        print(
            "No Mac, para montar ao entrar: Ajustes > Geral > Itens de "
            "Início de Sessão, ou rode `hades mount` quando precisar. "
            "A pasta padrão é ~/CofreDeHades e aparece no Finder."
        )
        return 0
    path = desktop.install_systemd_service()
    print(f"Serviço criado (ainda não ativado): {path}")
    print("Para montar automaticamente ao entrar na sua sessão:")
    print("  systemctl --user daemon-reload")
    print("  systemctl --user enable --now cofre-de-hades.service")
    print("Para desativar depois:")
    print("  systemctl --user disable --now cofre-de-hades.service")
    print("Atenção: o serviço pede a senha do cofre no terminal; "
          "sem desbloqueio automático, ele só funciona se você "
          "acompanhar a abertura. Veja o README.")
    return 0


def config_cmd(args: argparse.Namespace) -> int:
    cfg = cfgmod.load_config()
    if args.key is None:
        print("Configuração do Cofre de Hades")
        print(f"  pasta montada      : {cfg.mount_path}")
        print(f"  cache interno      : {cfg.cache_path}")
        print(f"  limite do cache    : "
              f"{cfgmod.format_size(cfg.cache_limit_bytes)}")
        print(f"  tamanho das partes : {cfgmod.format_size(cfg.part_size)}")
        print("  verificar atualização: "
              + ("ligado (1× por dia, só avisa)"
                 if cfg.update_check_enabled else "desligado"))
        print("\nPara mudar:")
        print("  hades config cache-limit 10GB")
        print("  hades config cache-limit 500MB")
        print("  hades config part-size 32MiB")
        print("  hades config update-check off   (ou on)")
        print("\nVerificar agora: hades update")
        return 0
    if args.key == "update-check":
        choice = (args.value or "").strip().lower()
        if choice in ("on", "ligado", "sim", "s", "true", "1"):
            cfg.update_check_enabled = True
        elif choice in ("off", "desligado", "não", "nao", "n", "false", "0"):
            cfg.update_check_enabled = False
        else:
            print("erro: use `hades config update-check on` ou `off`")
            return 2
        cfgmod.save_config(cfg)
        print("verificação automática de atualização: "
              + ("ligada" if cfg.update_check_enabled else "desligada"))
        return 0
    try:
        value = cfgmod.parse_size(args.value or "")
    except ValueError as exc:
        print(f"erro: {exc}")
        return 2
    if args.key == "cache-limit":
        cfg.cache_limit_bytes = value
        cfgmod.save_config(cfg)
        print(f"limite do cache: {cfgmod.format_size(value)} "
              "(vale a partir da próxima sincronização/download)")
        return 0
    if args.key == "part-size":
        if value < 1024:
            print("erro: parte pequena demais (mínimo 1 KiB)")
            return 2
        cfg.part_size = value
        cfgmod.save_config(cfg)
        print(f"tamanho das partes novas: {cfgmod.format_size(value)} "
              "(partes antigas continuam legíveis)")
        return 0
    print(f"erro: configuração desconhecida: {args.key}")
    return 2


def update_cmd() -> int:
    """Verifica agora se há versão nova no GitHub.

    Código de saída: 0 = já está na mais recente; 3 = há atualização
    disponível; 2 = não deu para verificar.
    """
    print(f"Cofre de Hades v{__version__} — verificando atualizações…")
    try:
        info = updater.check_for_update()
    except updater.UpdateError as exc:
        print(f"Não deu para verificar: {exc}.")
        print(f"Você pode olhar manualmente em {updater.RELEASES_PAGE_URL}")
        return 2
    updater.record_check()
    if not info.available:
        if updater.parse_version(info.latest) < \
                updater.parse_version(info.current):
            print(f"A sua versão (v{info.current}) é mais nova que a "
                  f"publicada no GitHub (v{info.latest}).")
        else:
            print(f"Você já está na versão mais recente (v{info.latest}).")
        return 0
    print(f"Nova versão disponível: v{info.latest} "
          f"(você está na v{info.current}).")
    if info.notes:
        print("\nNovidades:")
        print(info.notes)
    print(f"\nBaixe em: {info.url}")
    if info.asset_name and info.asset_url:
        print(f"Arquivo para este computador: {info.asset_name}")
        print(f"  {info.asset_url}")
    print("Baixar e instalar continua manual: o programa só avisa, "
          "nunca troca a versão sozinho.")
    return 3


def status_cmd() -> int:
    cfg = cfgmod.load_config()
    print(f"Cofre de Hades — status (v{__version__}, interface gráfica e pasta montada)")
    print(f"  pasta montada      : {cfg.mount_path}")
    print(f"  cache interno      : {cfg.cache_path}")
    print(f"  limite do cache    : {cfgmod.format_size(cfg.cache_limit_bytes)}")
    print(f"  tamanho das partes : {cfgmod.format_size(cfg.part_size)}")
    print(f"  configuração       : {cfgmod.config_path()}")
    print(
        "  credenciais de API : "
        + ("salvas" if cfg.has_api_credentials else "ainda não criadas")
    )
    session = cfgmod.session_base().with_suffix(".session")
    print(
        "  sessão do Telegram : "
        + ("presente" if session.exists() else "ausente (login por QR pendente)")
    )
    print(
        "  índice local       : "
        + ("presente" if cfgmod.index_path().exists() else "ausente")
    )
    status = store.load_status()
    if status:
        print(f"  última sincronização: {status.get('last_sync')}")
        print(f"  arquivos conhecidos : {status.get('files_known')}")
        cache = status.get("cache") or {}
        if cache:
            counts = cache.get("counts", {})
            print(
                f"  cache na última vez : "
                f"{cfgmod.format_size(cache.get('usage', 0))} de "
                f"{cfgmod.format_size(cache.get('limit', 0))}; "
                f"{counts.get('cloud', 0)} só na nuvem, "
                f"{counts.get('pinned', 0)} fixado(s)"
            )
        print(f"  última rodada       : {status.get('last_stats')}")
    else:
        print("  última sincronização: nunca (rode `hades`)")
    return 0


def logout_cmd() -> int:
    print(
        "Isso apaga a sessão do Telegram guardada neste computador. "
        "Os arquivos no grupo e o cofre não são afetados; no próximo "
        "`hades` você lê o QR code de novo."
    )
    if not ask_yes_no("Apagar a sessão local?"):
        return 0
    removed = cfgmod.delete_session_files()
    cfg = cfgmod.load_config()
    cfg.account_id = None
    cfgmod.save_config(cfg)
    print(f"sessão apagada ({removed} arquivo(s)).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hades",
        description=(
            "Cofre de Hades — arquivos com armazenamento criptografado "
            "no Telegram. Arquivos remotos ficam só na nuvem e baixam ao "
            "clicar (get/open/browse), dentro de um cache local com limite "
            "(padrão 10 GiB). Sem comando, inicia a sincronização."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"hades {__version__}"
    )
    sub = parser.add_subparsers(dest="command")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--sync-dir", default=None,
                        help="cache interno de arquivos baixados (avançado)")

    run = sub.add_parser("run", parents=[common],
                         help="inicia a sincronização (padrão)")
    run.add_argument("--once", action="store_true",
                     help="sincroniza uma vez e sai")
    run.add_argument("--poll", type=float, default=15.0,
                     help="segundos entre checagens remotas (padrão: 15)")

    ls = sub.add_parser("ls", parents=[common],
                        help="lista o cofre (inclusive só na nuvem), sem baixar")
    ls.add_argument("folder", nargs="?", default="",
                    help="pasta dentro do cofre (padrão: raiz)")

    get = sub.add_parser("get", parents=[common],
                         help="baixa um arquivo para o cache local")
    get.add_argument("path", help="caminho do arquivo dentro do cofre")

    open_cmd = sub.add_parser(
        "open", parents=[common],
        help="baixa se preciso e abre com o programa padrão")
    open_cmd.add_argument("path", help="caminho do arquivo dentro do cofre")
    open_cmd.add_argument("--no-open", action="store_true",
                          help="só baixa para o cache, sem abrir")

    sub.add_parser("browse", parents=[common],
                   help="navegador interativo do cofre no terminal")

    pin = sub.add_parser("pin", parents=[common],
                         help="fixa arquivo/pasta neste computador (baixa e "
                              "protege do despejo)")
    pin.add_argument("path", help="caminho dentro do cofre")

    unpin = sub.add_parser("unpin", parents=[common],
                           help="desafixa (volta a poder ser despejado)")
    unpin.add_argument("path", help="caminho dentro do cofre")

    evict = sub.add_parser(
        "evict", parents=[common],
        help="despeja do cache local sem apagar do cofre")
    evict.add_argument("path", help="caminho dentro do cofre")

    sub.add_parser("cache", parents=[common],
                   help="mostra limite, uso e estados do cache")

    config = sub.add_parser("config", help="mostra/muda configurações")
    config.add_argument("key", nargs="?",
                        choices=["cache-limit", "part-size", "update-check"],
                        help="cache-limit, part-size ou update-check")
    config.add_argument("value", nargs="?",
                        help="valor, ex.: 10GB, 500MB, 32MiB, on, off")

    sub.add_parser(
        "update",
        help="verifica se há versão nova no GitHub (só avisa; "
             "baixar/instalar é manual)")

    gui = sub.add_parser("gui", parents=[common], help="abre a interface gráfica")
    gui.add_argument("--background", action="store_true",
                     help="inicia bloqueado no menu do macOS")
    gui.add_argument("--material", action="store_true",
                     help="abre a interface gráfica com Material Design 3")
    gui.add_argument("--opencode", action="store_true",
                     help="abre a interface gráfica no estilo OpenCode desktop")
    default_mount = cfgmod.default_mount_dir()
    mount = sub.add_parser(
        "mount", parents=[common],
        help=f"monta a pasta virtual (padrão {default_mount})")
    mount.add_argument("path", nargs="?", default=None,
                       help=f"ponto de montagem (padrão: {default_mount})")
    umount = sub.add_parser("umount", help="desmonta a pasta virtual")
    umount.add_argument("path", nargs="?", default=None,
                        help=f"ponto de montagem (padrão: {default_mount})")
    sub.add_parser(
        "autostart",
        help="cria o serviço de montagem no login (sem ativar sozinho)")

    sub.add_parser("status", help="mostra o estado local, sem conectar")
    sub.add_parser("logout", help="apaga a sessão local do Telegram")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "status":
        return status_cmd()
    if args.command == "logout":
        return logout_cmd()
    if args.command == "config":
        return config_cmd(args)
    if args.command == "update":
        return update_cmd()
    if args.command == "gui":
        if sys.platform == "darwin" and "hades_app" not in sys._xoptions:
            from .mac_app import executable
            binary = executable()
            if binary.is_file() and os.access(binary, os.X_OK):
                options = ["--background"] if args.background else []
                if args.sync_dir:
                    options.extend(["--sync-dir", args.sync_dir])
                os.execv(binary, [str(binary), *options])
        if args.material:
            from .material_gui import MaterialGui
            import tkinter as tk
            root = tk.Tk()
            MaterialGui(root, args)
            root.mainloop()
            return 0
        if args.opencode:
            from .opencode_gui import OpenCodeGui
            import tkinter as tk
            root = tk.Tk()
            OpenCodeGui(root, args)
            root.mainloop()
            return 0
        from .gui import run_gui

        return run_gui(args)
    if args.command == "mount":
        return mount_cmd(args)
    if args.command == "umount":
        return umount_cmd(args)
    if args.command == "autostart":
        return autostart_cmd()
    if args.command is None:
        args.command = "run"
        args.once = False
        args.poll = 15.0
        args.sync_dir = None
    try:
        if args.command == "run":
            return asyncio.run(run_async(args))
        return asyncio.run(connected_cmd(args))
    except KeyboardInterrupt:
        print("\nencerrando…")
        return 0


if __name__ == "__main__":
    sys.exit(main())
