"""Gateway do Telegram (única parte que conhece o Telethon).

API conferida na versão instalada do Telethon (1.46):
- `TelegramClient.qr_login()` -> QRLogin com `.url`, `.expires`,
  `.recreate()` e `.wait()` (levanta SessionPasswordNeededError se houver
  verificação em duas etapas);
- `functions.channels.CreateChannelRequest(megagroup=True, forum=True)`;
- `functions.messages.CreateForumTopicRequest` /
  `GetForumTopicsRequest`;
- enviar para um tópico = `reply_to=<id do tópico>` em
  send_message/send_file.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Callable

from telethon import TelegramClient, functions, types
from telethon.errors import FloodWaitError

from . import envelope
from .engine import SysMessage

GROUP_TITLE = "Cofre de Hades"
SYSTEM_TOPIC_TITLE = "_sistema"


class TelegramGateway:
    def __init__(
        self,
        client: TelegramClient,
        log: Callable[[str], None] = lambda msg: None,
    ) -> None:
        self.client = client
        self.log = log
        self.group = None  # entidade do supergrupo
        self.system_topic_id: int | None = None

    async def _with_flood_wait(self, coro_factory, what: str):
        """Executa respeitando o flood wait do Telegram."""
        for attempt in range(5):
            try:
                return await coro_factory()
            except FloodWaitError as exc:
                wait = int(exc.seconds) + 1
                self.log(
                    f"Telegram pediu para esperar {wait}s ({what}); aguardando…"
                )
                await asyncio.sleep(wait)
        raise RuntimeError(f"flood wait persistente em {what}")

    # ---------- grupo e tópicos ----------

    async def find_group(self):
        """Procura um supergrupo já existente com o título do cofre."""
        async for dialog in self.client.iter_dialogs():
            entity = dialog.entity
            if (
                isinstance(entity, types.Channel)
                and entity.megagroup
                and entity.title == GROUP_TITLE
            ):
                self.group = entity
                return entity
        return None

    async def ensure_group(self):
        group = await self.find_group()
        if group is None:
            self.log(f"criando supergrupo privado '{GROUP_TITLE}' com tópicos…")
            updates = await self._with_flood_wait(
                lambda: self.client(
                    functions.channels.CreateChannelRequest(
                        title=GROUP_TITLE,
                        about="Armazenamento criptografado do Cofre de Hades. "
                        "Não apague este grupo: ele guarda os arquivos.",
                        megagroup=True,
                        forum=True,
                    )
                ),
                "criar grupo",
            )
            for chat in getattr(updates, "chats", []):
                if isinstance(chat, types.Channel):
                    group = chat
                    break
            if group is None:
                group = await self.find_group()
            self.group = group
        elif not group.forum:
            self.log("ativando tópicos (fórum) no grupo existente…")
            await self._with_flood_wait(
                lambda: self.client(
                    functions.channels.ToggleForumRequest(
                        channel=group, enabled=True, tabs=False, sidebar=False
                    )
                ),
                "ativar fórum",
            )
            group = await self.find_group()
        return group

    async def list_topics(self) -> dict[str, int]:
        result = await self.client(
            functions.messages.GetForumTopicsRequest(
                peer=self.group,
                offset_date=None,
                offset_id=0,
                offset_topic=0,
                limit=100,
            )
        )
        topics: dict[str, int] = {}
        for topic in getattr(result, "topics", []):
            if isinstance(topic, types.ForumTopic):
                topics[topic.title] = topic.id
        return topics

    async def create_topic(self, title: str) -> int:
        updates = await self._with_flood_wait(
            lambda: self.client(
                functions.messages.CreateForumTopicRequest(
                    peer=self.group, title=title
                )
            ),
            "criar tópico",
        )
        # O id do tópico é o id da mensagem de serviço que o criou.
        for update in getattr(updates, "updates", []):
            message = getattr(update, "message", None)
            if message is not None and getattr(message, "id", None):
                return int(message.id)
        topics = await self.list_topics()
        if title in topics:
            return topics[title]
        raise RuntimeError(f"não consegui descobrir o id do tópico {title}")

    async def ensure_system_topic(self) -> int:
        topics = await self.list_topics()
        if SYSTEM_TOPIC_TITLE in topics:
            self.system_topic_id = topics[SYSTEM_TOPIC_TITLE]
        else:
            self.system_topic_id = await self.create_topic(SYSTEM_TOPIC_TITLE)
        return self.system_topic_id

    # ---------- mensagens do _sistema ----------

    @staticmethod
    def _topic_id_of(message) -> int | None:
        reply = getattr(message, "reply_to", None)
        if reply is None:
            return None
        return getattr(reply, "reply_to_top_id", None) or getattr(
            reply, "reply_to_msg_id", None
        )

    async def list_system_messages(self, min_id: int = 0) -> list[SysMessage]:
        found: list[SysMessage] = []
        async for message in self.client.iter_messages(
            self.group, min_id=min_id, reverse=True
        ):
            text = getattr(message, "message", None) or None
            caption = text if getattr(message, "media", None) else None
            is_system_topic = (
                self.system_topic_id is not None
                and self._topic_id_of(message) == self.system_topic_id
            )
            if not (is_system_topic or envelope.is_system_text(text)):
                continue
            found.append(
                SysMessage(
                    id=int(message.id),
                    text=text,
                    caption=caption,
                    has_file=bool(getattr(message, "media", None)),
                )
            )
        return found

    async def publish_system_text(self, text: str) -> int:
        message = await self._with_flood_wait(
            lambda: self.client.send_message(
                self.group, text, reply_to=self.system_topic_id
            ),
            "publicar evento",
        )
        return int(message.id)

    async def publish_system_file(self, path: Path, caption: str) -> int:
        message = await self._with_flood_wait(
            lambda: self.client.send_file(
                self.group,
                str(path),
                caption=caption,
                force_document=True,
                reply_to=self.system_topic_id,
            ),
            "publicar arquivo do sistema",
        )
        return int(message.id)

    async def pin_message(self, message_id: int) -> None:
        try:
            await self.client.pin_message(self.group, message_id, notify=False)
        except Exception:
            pass  # fixar é conveniência, não requisito

    # ---------- blobs ----------

    async def upload_blob(self, topic_id: int, path: Path, caption: str) -> int:
        size = path.stat().st_size
        last_pct = [-1]

        def progress(sent: int, total: int) -> None:
            if total and size > 10 * 1024 * 1024:
                pct = int(sent * 100 / total)
                if pct >= last_pct[0] + 10:
                    last_pct[0] = pct
                    self.log(f"  enviando parte: {pct}%")

        message = await self._with_flood_wait(
            lambda: self.client.send_file(
                self.group,
                str(path),
                caption=caption,
                force_document=True,
                reply_to=topic_id,
                progress_callback=progress,
            ),
            "enviar arquivo",
        )
        return int(message.id)

    async def download_file(self, message_id: int, dest: Path) -> None:
        messages = await self.client.get_messages(self.group, ids=message_id)
        message = messages[0] if isinstance(messages, list) else messages
        if message is None:
            raise RuntimeError(f"mensagem {message_id} não encontrada no grupo")
        result = await self._with_flood_wait(
            lambda: self.client.download_media(message, file=str(dest)),
            "baixar arquivo",
        )
        if not result or not dest.exists():
            raise RuntimeError(f"download da mensagem {message_id} falhou")

    async def delete_verified(self, blob: dict) -> None:
        """Exclui só mensagens conferidas no grupo do cofre e confirma ausência."""
        parts = blob["parts"]
        expected = {int(p["message_id"]): envelope.blob_caption(blob["blob_id"], i, len(parts))
                    for i, p in enumerate(parts)}
        if not self.group or len(expected) != len(parts) or not expected:
            raise ValueError("Identificadores de partes inválidos.")
        ids = list(expected)
        for start in range(0, len(ids), 100):
            batch = ids[start:start + 100]

            async def lookup():
                result = await self.client.get_messages(self.group, ids=batch)
                if len(result) != len(batch):
                    raise RuntimeError("Resposta incompleta do Telegram.")
                return result

            found = []
            for mid, msg in zip(batch, await lookup()):
                if msg is None:
                    continue
                if msg.id != mid or not msg.document or msg.message != expected[mid]:
                    raise ValueError("A mensagem não corresponde à parte esperada.")
                found.append(mid)
            if found:
                await self.client.delete_messages(self.group, found, revoke=True)
            if any(msg is not None for msg in await lookup()):
                raise RuntimeError("O Telegram ainda retorna partes deste arquivo.")
