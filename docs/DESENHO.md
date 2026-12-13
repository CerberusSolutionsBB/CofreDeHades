# Cofre de Hades — desenho do projeto

> Nome escolhido por Luiz em 13/12/2026, seguindo o tema da Cerberus Solutions: Hades é o senhor do mundo dos mortos e das riquezas guardadas debaixo da terra, e quem vigia a entrada é o Cérbero. Documento de desenho feito em 13/12/2026, a pedido de Luiz. Nenhum código foi escrito ainda.
>
> **Decisões de Luiz em 13/12/2026:** conta **dedicada** só para o armazenamento; **cofre criptografado desde o início** — nada sobe para o Telegram em texto puro, nem conteúdo, nem nome de arquivo, nem estrutura de pastas; **uso pessoal** (não é produto da Cerberus); e o desbloqueio do cofre é uma **opção dentro do programa**, escolhida por ele em cada computador.

## 1. Visão

Um aplicativo para **Linux e Mac** que sincroniza automaticamente uma pasta local (ex.: `~/CofreDeHades`) usando o **Telegram como armazenamento**, com experiência parecida com Google Drive / OneDrive / Mega: o usuário só joga o arquivo na pasta e ele aparece nos outros computadores.

### Objetivos
- Sincronização automática nos dois sentidos entre Linux e Mac.
- Privacidade de verdade: o Telegram guarda apenas dados criptografados; quem olhar o grupo — ou vazar a conta — não lê conteúdo, nomes nem pastas.
- Funcionar offline e reconciliar quando a conexão voltar.
- Não perder arquivo em conflito: em dúvida, guardar as duas versões.

### Não-objetivos (pelo menos no começo)
- Edição colaborativa em tempo real (tipo Google Docs).
- Links públicos de compartilhamento e permissões por pessoa.
- Streaming de vídeo / abertura parcial de arquivo grande.
- Substituir backup: o Telegram não foi feito para isso e não oferece garantia desse uso.

## 2. Decisões principais

| Decisão | Escolha | Motivo |
|---|---|---|
| Organização no Telegram | **Um** supergrupo privado com tópicos (fórum) | Um grupo por pasta estoura limites, não aninha e vira bagunça de administrar |
| Pasta → Telegram | Pasta de primeiro nível = tópico com **nome opaco** (ex.: `cofre-7f3a`); subpastas = metadado criptografado | Nome de pasta também é dado privado; o mapa tópico ↔ pasta só existe dentro do cofre |
| Conta | **Dedicada**, só para armazenamento, separada da conta pessoal | Se a sessão vazar, não vazam conversas pessoais; e o conteúdo já vai criptografado de qualquer forma |
| Acesso ao Telegram | Conta de usuário via **MTProto** (Telethon) | Bot API comum limita a 50 MB de envio / 20 MB de download; conta envia até 2 GB por arquivo (4 GB com Premium) |
| Linguagem | Python no núcleo | Rápido de desenvolver, roda igual em Linux e Mac, Telethon e watchdog são maduros |
| Índice local | SQLite criptografado (SQLCipher), chave no cofre do sistema | O índice guarda nomes e caminhos; não pode ficar em texto puro no disco |
| Unidade de sincronização | Arquivo inteiro (v1) | Simples e confiável; sincronização por blocos fica para a v2 |
| Arquivo acima do limite | Dividir em partes e remontar | Contorna o teto por arquivo do Telegram |
| Criptografia | **Desde o início, para tudo**: conteúdo, nomes, caminhos, eventos e manifesto | Decisão de Luiz; formato já nasce criptografado, sem migração futura. Perde-se pré-visualização e busca no Telegram — aceito |

## 3. Arquitetura

```text
┌───────────────────────────── Computador (Linux / Mac) ─────────────────────────────┐
│                                                                                    │
│  ~/CofreDeHades/                                                                   │
│       │  mudanças                                                                  │
│       ▼                                                                            │
│  Watcher (watchdog) ──► Scanner + Hash (SHA-256) ──► Motor de sincronização        │
│                                                            │        ▲              │
│                                                            ▼        │              │
│                                                     Fila de operações (SQLite)     │
│                                                            │                       │
│  Interface (bandeja/menu) ◄── estado ── Índice local (SQLite criptografado)        │
│                                                            │                       │
│                                                     Cofre (criptografa tudo)       │
│                                                            │                       │
│                                                     Gateway Telegram (Telethon)    │
└────────────────────────────────────────────────────────────┼───────────────────────┘
                                                             │ MTProto, conta dedicada
                                                             ▼
                              Supergrupo privado (fórum) — só dados criptografados
                              ├── tópico _sistema   → eventos e manifesto criptografados
                              ├── tópico cofre-7f3a → blobs de uma pasta de 1º nível
                              ├── tópico cofre-91bc → blobs de outra pasta
                              └── tópico cofre-c204 → …
```

Componentes:

- **Watcher**: escuta o sistema de arquivos (inotify no Linux, FSEvents no Mac, via watchdog). Agrupa eventos em rajada (debounce de ~2 s) e só considera o arquivo quando o tamanho para de mudar, para não enviar arquivo ainda sendo copiado.
- **Scanner**: varredura completa na inicialização e periodicamente, para pegar o que o watcher perdeu (ex.: mudanças com o app fechado).
- **Motor de sincronização**: compara três estados — arquivo local, último estado sincronizado e estado remoto — e decide enviar, baixar, apagar ou declarar conflito.
- **Fila de operações**: persistida no SQLite, para sobreviver a fechar o app ou cair a energia no meio de um envio.
- **Cofre**: criptografa e descriptografa conteúdo e metadados; guarda as chaves (seção 8). Nada passa para o gateway sem passar por ele.
- **Gateway Telegram**: única parte que conhece o Telethon. Isola o resto do app e permite trocar por TDLib no futuro, e testar o motor com um gateway falso.
- **Interface**: ícone na bandeja (Linux) / barra de menus (Mac) + janela simples de status, fila, conflitos e configurações. PySide6 cobre os dois sistemas.

## 4. Modelo de dados no Telegram

### 4.1 Tipos de mensagem

1. **Arquivo (blob)**: conteúdo já criptografado, enviado como documento ao tópico opaco da pasta de primeiro nível, com nome aleatório (ex.: `9f2c….bin`). A legenda carrega só um cabeçalho curto e sem significado: `TD1|<blob_id>|<parte i/n>`.
2. **Evento**: mensagem no tópico `_sistema` registrando cada operação (`put`, `delete`, `rename`, `move`, `mkdir`, `rmdir`), com o JSON **criptografado** — por fora, é só um bloco de texto ilegível com um cabeçalho de versão. É o "log" do sistema de arquivos.
3. **Manifesto**: snapshot completo do índice, criptografado, enviado periodicamente ao `_sistema`. Um computador novo baixa o manifesto mais recente, descriptografa com a senha do cofre e só reproduz os eventos posteriores a ele, em vez de reler todo o histórico.
4. **Cabeçalho do cofre**: mensagem fixada no `_sistema` com os parâmetros públicos de derivação de chave e a chave-mestra embrulhada pela senha (seção 8). É o que permite um computador novo abrir o cofre só com a senha — sem ela, é ruído.

O ID da mensagem de evento no grupo funciona como **relógio global**: é crescente e igual para todos os computadores, então a ordem dos eventos não depende do relógio de cada máquina.

### 4.2 Identidades

- `file_id`: UUID estável do arquivo; sobrevive a renomear e mover. Só aparece dentro de metadado criptografado.
- `blob_id`: UUID aleatório do conteúdo criptografado. **Não** é o hash do arquivo original: hash em texto puro permitiria a quem visse o grupo testar se um arquivo conhecido está lá dentro. O hash SHA-256 do conteúdo original fica só dentro do metadado criptografado — é ele que permite deduplicar (conteúdo igual em duas pastas sobe uma vez só) sem vazar nada.
- `version_id`: cada alteração gera uma versão nova, apontando para a versão anterior (`parent_version`). É isso que permite detectar edição simultânea em dois computadores.

### 4.3 Exemplo de evento (antes de criptografar)

```json
{
  "v": 1,
  "op": "put",
  "file_id": "9f2c…",
  "path": "Projetos/Plus/contrato.pdf",
  "blob_id": "b77e…",
  "content_hash": "sha256:ab12…",
  "size": 248120,
  "mtime": "2026-12-13T13:00:00-03:00",
  "parent_version": "7be1…",
  "version": "c41d…",
  "device": "7f3a…",
  "parts": [{ "topic": 12, "message_id": 4815 }]
}
```

No Telegram, esse JSON nunca aparece assim: vai criptografado, e o dispositivo é identificado por UUID, não por nome.

### 4.4 Arquivos grandes

A criptografia é feita em blocos (ex.: 4 MiB), em fluxo, para não precisar carregar o arquivo inteiro na memória nem gerar um temporário gigante. Acima de um teto seguro (ex.: 1,8 GB sem Premium), o resultado criptografado é dividido em partes numeradas, cada uma uma mensagem no mesmo tópico. O download baixa as partes, descriptografa conferindo a autenticação de cada bloco e o hash final do conteúdo antes de entregar o arquivo. Parte que falhar ou vier adulterada é rebaixada sozinha; bloco fora de ordem ou truncado é detectado e rejeitado.

### 4.5 Lixeira e versões

Apagar localmente gera evento `delete`, mas a mensagem do arquivo **não** é apagada de imediato: fica retida por 30 dias (configurável) para permitir restaurar e recuperar versão anterior. Só depois desse prazo o app apaga as mensagens antigas no Telegram.

## 5. Banco local (SQLite criptografado)

Tabelas principais:

- `files`: file_id, caminho, blob_id atual, versão atual, tamanho, mtime, estado (sincronizado / pendente / conflito / apagado).
- `blobs`: blob_id, tamanho, lista de partes (tópico + message_id), referências.
- `queue`: operações pendentes com tentativas, próximo horário de retry e erro.
- `topics`: pasta de primeiro nível ↔ topic_id.
- `sync_state`: último evento processado, manifesto aplicado, device_id.
- `conflicts`: conflitos aguardando decisão do usuário.

O banco guarda nomes e caminhos, então é criptografado com SQLCipher e a chave fica no cofre do sistema operacional. Se ele for perdido ou corrompido, o app reconstrói tudo a partir do manifesto + eventos, depois de abrir o cofre com a senha. O banco local é cache, nunca a única cópia da verdade.

## 6. Fluxos principais

### 6.1 Primeira instalação
1. Criar a **conta dedicada** do Telegram (número próprio, verificação em duas etapas, privacidade fechada: ninguém encontra pelo número, foto e nome mínimos). Evitar número virtual descartável: se o número for perdido ou reciclado, a conta vai junto.
2. Login no app com essa conta (telefone + código + senha de dois fatores).
3. App cria o supergrupo privado, ativa tópicos e cria o tópico `_sistema`.
4. Usuário define a **senha do cofre**; o app gera a chave-mestra, publica o cabeçalho do cofre e mostra o **kit de recuperação** (chave de emergência para guardar fora do computador). Só libera o primeiro envio depois de confirmar que o kit foi guardado.
5. Usuário escolhe a pasta local; app cria um tópico de nome opaco para cada pasta de primeiro nível.
6. Varredura inicial criptografa e envia o que já existir na pasta (com confirmação mostrando total de arquivos e tamanho).

### 6.2 Arquivo novo ou alterado
Watcher detecta → espera estabilizar → calcula hash → se esse conteúdo já existe no cofre, só registra o evento → senão criptografa e envia o blob ao tópico opaco da pasta → publica o evento `put` criptografado no `_sistema` → marca como sincronizado.

### 6.3 Mudança vinda de outro computador
App escuta mensagens novas no `_sistema` → descriptografa e aplica o evento: baixa o blob para um temporário, descriptografa conferindo autenticação e hash, e só então move para o lugar definitivo (nunca deixa arquivo pela metade na pasta).

### 6.4 Renomear / mover / apagar
Só evento de metadado criptografado, sem reenviar conteúdo. Mover entre pastas de primeiro nível diferentes não move a mensagem de tópico (o tópico é só organização interna e tem nome opaco); o caminho verdadeiro é o do metadado.

### 6.5 Computador novo
Login na conta dedicada → baixa o cabeçalho do cofre → usuário digita a senha (ou usa o kit de recuperação) → baixa e descriptografa o manifesto mais recente → reproduz eventos posteriores → baixa e descriptografa os arquivos (com opção de sincronização seletiva: baixar só algumas pastas e deixar o resto "na nuvem"). Sem a senha, o computador novo não enxerga nem a lista de arquivos.

### 6.6 Offline
Mudanças locais entram na fila. Ao reconectar, o app primeiro processa os eventos remotos que perdeu, depois envia os seus, resolvendo conflitos pela regra da seção 7.

## 7. Conflitos

A decisão usa comparação de três vias: conteúdo local, última versão sincronizada conhecida e versão remota atual.

| Situação | Resultado |
|---|---|
| Só mudou local | Envia |
| Só mudou remoto | Baixa |
| Mudou dos dois lados, conteúdo igual | Nada a fazer |
| Mudou dos dois lados, conteúdo diferente | **Conflito**: mantém a versão remota no nome original e salva a local como `arquivo (conflito Mac 2026-12-13 14h05).ext`; avisa o usuário |
| Apagado de um lado, editado do outro | A edição vence; arquivo é restaurado e o usuário é avisado |
| Apagado dos dois lados | Apaga |
| Renomeado dos dois lados para nomes diferentes | Conflito de nome: mantém os dois caminhos apontando para o mesmo conteúdo e avisa |

Regra de ouro: **nunca sobrescrever nem apagar em silêncio**. Na dúvida, duplicar e avisar.

## 8. Segurança e privacidade

Decisão de Luiz: **conta dedicada + cofre criptografado desde o início**. São duas camadas independentes: a conta dedicada protege as conversas pessoais se algo vazar; o cofre protege os arquivos mesmo de quem tiver acesso total à conta dedicada e ao grupo.

### 8.1 Conta dedicada
- Número próprio e permanente (nada de número virtual descartável), verificação em duas etapas com senha forte e e-mail de recuperação.
- Privacidade fechada: ninguém encontra pelo número, sem foto pessoal, nome neutro, sem entrar em grupos nem conversar com ninguém — conta que só fala com o próprio grupo de armazenamento chama menos atenção e corre menos risco.
- Grupo **privado**, sem link de convite, só a conta dedicada dentro.
- Sessões: cada computador (Linux e Mac) tem sua sessão; revisar periodicamente em "dispositivos conectados" e encerrar qualquer sessão desconhecida.
- Manter o número ativo (recarga/uso mínimo) para a operadora não reciclar a linha.

### 8.2 Cofre: como as chaves funcionam
- Na criação, o app gera uma **chave-mestra** aleatória. A senha do usuário, passada por **Argon2id**, gera uma chave que **embrulha** (criptografa) a chave-mestra; esse pacote vai no cabeçalho do cofre, no `_sistema`.
- Cada arquivo tem sua **chave própria** aleatória, embrulhada pela chave-mestra e guardada no metadado criptografado. Conteúdo é cifrado com **AES-256-GCM** em blocos, cada bloco autenticado e amarrado à posição dele — bloco adulterado, trocado de lugar ou cortado é detectado.
- Trocar a senha só reembrulha a chave-mestra: instantâneo, sem reenviar nada. Trocar a chave-mestra (ex.: suspeita de vazamento) reembrulha as chaves dos arquivos: só metadado, sem reenviar conteúdo.
- **Kit de recuperação**: chave de emergência gerada na criação, para guardar impressa ou em gerenciador de senhas, fora dos computadores sincronizados. Sem senha e sem kit, **não há recuperação** — nem pelo Telegram, nem por suporte. É o preço da privacidade de verdade, e o app precisa dizer isso com todas as letras na criação do cofre.
- No computador, a chave-mestra desbloqueada e a sessão do Telegram ficam no cofre do sistema (Keychain no Mac, Secret Service no Linux). **O desbloqueio é uma opção dentro do programa**, decidida por Luiz e alterável a qualquer momento, por computador: automático ao entrar no sistema (conveniente; a sincronização roda sozinha) ou senha a cada abertura do app (enquanto não digitar, nada sincroniza). Pode ser automático no Mac e com senha no Linux, por exemplo. Observação honesta: os arquivos já sincronizados ficam legíveis na pasta local de qualquer forma; proteger o computador desligado é papel da criptografia de disco (FileVault no Mac, LUKS no Linux).

### 8.3 O que ainda vaza (e o que não vaza)
Não vaza: conteúdo, nomes de arquivos e pastas, estrutura, tipos de arquivo, qual arquivo mudou.
Ainda vaza para quem vir o grupo ou o tráfego: quantidade de arquivos, tamanho aproximado de cada um, horários de atividade e volume total. Se um dia isso incomodar, dá para aplicar preenchimento (padding) para tamanhos padronizados, ao custo de mais banda e espaço — fora do MVP.

### 8.4 Credenciais de API
`api_id`/`api_hash` são criados em my.telegram.org com a conta dedicada. Como o **uso é pessoal** (decisão de Luiz), não há distribuição, instalador assinado nem credencial embutida para terceiros: o programa é feito para os computadores dele.

## 9. Limites do Telegram e como lidar

| Limite | Impacto | Mitigação |
|---|---|---|
| 2 GB por arquivo (4 GB Premium) | Arquivo maior não sobe inteiro | Dividir em partes |
| Ritmo de envio / flood wait | Muitos arquivos pequenos = muitas mensagens | Fila com ritmo controlado, retry com espera exponencial, respeitar o tempo que o Telegram mandar esperar |
| Legenda e mensagem têm teto de caracteres | Metadado grande não cabe na legenda | Metadado completo vai no evento JSON; legenda só com cabeçalho curto; evento grande é fatiado ou vai como arquivo |
| Sem garantia de armazenamento | Conta banida ou grupo apagado = perda | Avisar no app; nunca vender como backup único; exportação completa em um clique |
| Recompressão de mídia | Foto/vídeo perderia qualidade | Enviar tudo como documento |
| Maiúsculas/minúsculas e nomes | Linux diferencia `A.txt` de `a.txt`; Mac (APFS padrão) não | Detectar colisão de caixa e tratar como conflito de nome |
| Caracteres e nomes reservados | Nomes válidos num sistema podem não ser no outro | Validar e avisar, sem renomear em silêncio |

## 10. Interface

- Ícone de bandeja/menu com estados: sincronizado, sincronizando (com %), pausado, erro, conflito.
- Janela principal: pastas sincronizadas (com liga/desliga por pasta), fila atual, histórico recente, conflitos aguardando decisão, uso de espaço.
- Configurações: pasta local, limite de banda, iniciar com o sistema, dias de lixeira, desbloqueio do cofre (automático ou com senha), trocar senha do cofre, ignorar padrões (`.git`, `node_modules`, temporários).
- CLI para uso avançado e depuração: `hades init | status | sync | pause | doctor | restore`.

## 11. Estrutura do repositório

```text
cofre-de-hades/
├── pyproject.toml
├── src/hades/
│   ├── __main__.py        # entrada CLI/GUI
│   ├── watcher.py         # watchdog + debounce
│   ├── scanner.py         # varredura e hash
│   ├── engine.py          # motor de sincronização e conflitos
│   ├── queue.py           # fila persistida
│   ├── store.py           # SQLite
│   ├── manifest.py        # manifesto e eventos
│   ├── telegram_gateway.py# Telethon isolado atrás de interface
│   ├── crypto.py          # cofre: chaves, AES-256-GCM em blocos, Argon2id
│   └── ui/                # PySide6: bandeja, janela, configurações
├── tests/
│   ├── test_engine.py     # matriz de decisões com gateway falso
│   └── test_conflicts.py
└── packaging/
    ├── linux/             # AppImage / .deb, autostart
    └── macos/             # .app / .dmg, launch agent
```

## 12. Roadmap

### Fase 0 — Prova de conceito (CLI, sem interface)
Conta dedicada, login, criar grupo com tópicos opacos, criar o cofre (senha, chave-mestra, kit de recuperação), enviar uma pasta criptografada, baixar e descriptografar em outra máquina.
**Pronto quando:** um arquivo colocado na pasta do Linux aparece no Mac sem intervenção — e olhando o grupo no Telegram só se vê dado ilegível.

### Fase 1 — MVP sincronizando de verdade
Watcher, fila persistida, eventos e manifesto criptografados, renomear/mover/apagar, offline, conflitos pela regra de duplicar, arquivo grande em partes, ícone de bandeja com status, desbloqueio do cofre pelo cofre do sistema.
**Pronto quando:** uma semana de uso real nos dois computadores sem perda nem duplicação indevida, incluindo desligar no meio de um envio grande e restaurar tudo num computador limpo só com conta, senha e kit.

### Fase 2 — Conforto
Janela completa, sincronização seletiva, lixeira e restauração de versão pela interface, limite de banda, instaladores simples para uso pessoal (AppImage/.deb e .app/.dmg, sem notarização).
**Pronto quando:** instalar do zero num computador limpo, sem terminal.

### Fase 3 — Robustez e recuperação
Exportação/importação completa do cofre, `doctor` que confere integridade de tudo contra o Telegram, troca de chave-mestra, preenchimento de tamanho opcional.
**Pronto quando:** apagar o banco local e reconstruir só com a senha e o Telegram, e exportar tudo para fora do Telegram em um clique.

### Fase 4 — Só se um dia mudar de ideia
Uso é pessoal, então nada aqui é compromisso: Windows, sincronização por blocos para arquivo grande alterado, compartilhamento de pasta com outra conta. Se um dia virar produto da Cerberus, revisar antes termos do Telegram, credenciais de API e instaladores assinados.

Estimativa grosseira, em ritmo de projeto paralelo: fase 0 em poucos dias de trabalho focado; fase 1, algumas semanas. O gargalo não é enviar arquivo, é a matriz de conflitos e os casos de borda.

## 13. Testes que importam

- Matriz de decisões do motor (seção 7) com gateway falso, sem rede.
- Matar o app no meio de envio e de download; retomar sem duplicar nem corromper.
- Dois computadores editando offline e reconectando em ordens diferentes.
- Arquivo maior que o limite, com falha numa parte.
- Nomes com acento, emoji, espaços no fim, colisão de maiúsculas entre Linux e Mac.
- Pasta com milhares de arquivos pequenos (ritmo e fila).
- Arquivo aberto e sendo escrito por outro programa durante a sincronização.
- Links simbólicos: não seguir por padrão; registrar e avisar.
- Permissões e atributos estendidos: fora do escopo da v1, documentar que não são preservados.
- Cofre: senha errada não abre nada; kit de recuperação abre; bloco adulterado, reordenado ou truncado é rejeitado; trocar a senha não exige reenvio; computador limpo restaura só com conta + senha.

## 14. Riscos

1. **Dependência de plataforma**: o Telegram pode mudar limites, apertar automação ou encerrar a conta. Mitigação: exportação completa sempre disponível e núcleo desacoplado do gateway, para trocar o armazenamento no futuro.
2. **Uso como backup único**: o maior risco é humano. O app deve deixar claro que sincronização não é backup — apagar errado sincroniza o erro para todo lado, e a lixeira de 30 dias é a rede de proteção.
3. **Sessão vazada**: quem tem a sessão da conta dedicada vê o grupo, mas só dado criptografado — sem a senha do cofre, não lê nada. E as conversas pessoais nem estão nessa conta. Cofre do sistema + 2FA completam a defesa.
4. **Senha e kit perdidos**: sem os dois, os arquivos são irrecuperáveis por desenho. Mitigação é processo: kit guardado fora dos computadores, teste de restauração na fase 1 e lembrete periódico no app.
5. **Número da conta dedicada perdido**: linha reciclada pela operadora pode custar a conta. Manter a linha ativa e o e-mail de recuperação atualizado; a exportação completa é o plano B.
6. **Escala de arquivos pequenos**: pastas de código com `node_modules` podem gerar dezenas de milhares de mensagens. Padrões ignorados por padrão e aviso ao adicionar pasta gigante.

## 15. Decisões

### Já decididas por Luiz (13/12/2026)
- **Conta dedicada** só para armazenamento, separada da conta pessoal.
- **Cofre criptografado desde o início**, para conteúdo e metadados.
- **Uso pessoal**: programa para os computadores dele, sem distribuição nem produto da Cerberus.
- **Desbloqueio do cofre é opção dentro do programa**: automático ou senha a cada abertura, escolha dele, por computador, alterável quando quiser.
- **Nome definitivo: Cofre de Hades** (escolhido por Luiz; "Tártaro Drive" era só sugestão provisória e foi descartado).
- **Pasta única sincronizada** (ex.: `~/CofreDeHades`), modelo Google Drive/OneDrive: está dentro, sincroniza; está fora, não. Subpastas ilimitadas dentro dela. A arquitetura fica preparada para várias pastas no futuro, se ele sentir falta.

- **Linguagem: Python** (decisão de Luiz em 13/12/2026, para ver funcionando logo; Rust foi avaliado pela questão da memória e ficou registrado no apêndice, seção 16, como caminho futuro se o consumo do processo residente incomodar).

### Ainda em aberto
- Nenhuma decisão pendente. Próximo passo, quando Luiz quiser: fase 0 (prova de conceito), que depende do número da conta dedicada.

## 16. Apêndice: e se for em Rust? (levantado por Luiz em 13/12/2026)

Sim, funcionaria — e para um programa que fica residente o dia inteiro vigiando pasta, Rust tem vantagens reais. O desenho acima assume Python; esta seção registra a comparação para a decisão ser consciente. Nada muda no desenho até Luiz decidir.

### O que Rust ganha
- **Memória**: sem coletor de lixo e sem interpretador, o processo parado consome poucos MB e acorda instantâneo. Python parado fica na casa das dezenas de MB. Para algo que vive na bandeja 24h, isso pesa.
- **Segurança de memória**: o compilador impede classes inteiras de erro (acesso inválido, corrida de dados entre threads) — valioso num programa que lida com criptografia, fila concorrente e arquivo grande em fluxo.
- **Binário único**: um executável por sistema, sem runtime para instalar nem ambiente virtual para quebrar. Atualizar é trocar um arquivo.
- **Ecossistema pronto para as peças**: `notify` (vigiar pasta), `rusqlite` com SQLCipher (índice), `aes-gcm` e `argon2` (cofre), `keyring` (cofre do sistema), `tokio` (concorrência), Tauri ou `tray-icon` (bandeja/interface).

### O que Rust custa
- **Velocidade de desenvolvimento**: o motor de sincronização tem muita regra e caso de borda; em Python itera-se mais rápido, e o gargalo do sistema é a rede e os limites do Telegram, não CPU nem RAM. Python também funciona de forma efetiva aqui.
- **Biblioteca do Telegram menos madura que o Telethon**: as opções são o `grammers` (MTProto puro em Rust, ativo, mas com interface de alto nível ainda em formação e cripto sem auditoria) ou o `tdlib-rs` (ligação para a TDLib oficial em C++, multiplataforma, com binários pré-compilados). As duas funcionam; nenhuma tem a rodagem do Telethon.
- **Interface gráfica**: PySide6 é mais direto; em Rust o caminho natural é Tauri (interface web) ou egui, cada um com seu aprendizado.

### Recomendação registrada
- Se a prioridade é **ver funcionando logo** e validar a lógica de sincronização: Python na fase 0/1, mantendo o formato de dados (eventos, manifesto, cofre) bem especificado para uma eventual reescrita não perder nada.
- Se a prioridade é **o programa definitivo, leve e robusto**, e o prazo não aperta: Rust desde o início, com `tdlib-rs` como gateway do Telegram, aceitando desenvolver mais devagar.
- O que **não** vale: começar em Python "para depois reescrever" sem decidir isso antes — reescrita quase nunca acontece, e o programa pessoal fica sendo o que foi feito primeiro.

## 17. Arquivos sob demanda e cache de 10 GB (requisito de Luiz, 13/12/2026)

Cenário levantado por Luiz: se o cofre crescer para muito além do disco do computador (no limite, 1 PB no Telegram), sincronizar tudo localmente é impossível. O programa precisa **mostrar** tudo que existe no Telegram e só **baixar ao clicar/abrir**, mantendo um **cache local de até 10 GB** (configurável).

### Como funciona
- O índice/manifesto criptografado guarda nome, caminho, tamanho e localização de todos os arquivos: é isso que permite navegar e buscar sem baixar conteúdo. Metadado é pequeno perto do conteúdo; mesmo assim, com milhões de arquivos o manifesto precisa ser fatiado por pasta e carregado sob demanda, não inteiro de uma vez.
- Cada arquivo tem um estado local: **só na nuvem** (visível, sem ocupar disco), **em cache** (baixado recentemente), **fixado** (sempre local, a pedido do usuário), **sujo** (alterado localmente, ainda não enviado) e **sincronizando**.
- Ao abrir um arquivo só na nuvem, o programa baixa, descriptografa, entrega e guarda no cache. Se o cache passar do limite (10 GB), os arquivos limpos menos usados recentemente são despejados (LRU) e voltam a ser só na nuvem. Arquivo fixado, aberto ou sujo **nunca** é despejado; arquivo novo criado localmente sobe e depois pode ser despejado como os outros.
- Arquivo maior que o próprio cache: baixa em fluxo por blocos, sem precisar caber inteiro no cache, e não fica retido.

### O que muda no formato (decidir antes de acumular dados)
- As partes no Telegram hoje podem ter até 1,8 GB: grande demais para baixar só um pedaço. Para abertura rápida e leitura parcial (ex.: avançar um vídeo), o conteúdo passa a ser fatiado em **pedaços menores, da ordem de 16–64 MB**, cada um uma mensagem; o clique baixa só os pedaços necessários. O custo é mais mensagens; o ganho é abertura e busca de posição rápidas.
- A criptografia em blocos de 4 MiB já permite descriptografar um trecho sem ler o arquivo inteiro; o fatiamento menor alinha o transporte a isso.

### Como o arquivo aparece para o usuário (três caminhos, em ordem de esforço)
1. **Navegador dentro do programa** (fase 1): janela listando pastas e arquivos do cofre, com estado de cada um; clicar baixa para o cache e abre. Simples, igual nos dois sistemas, sem mexer no sistema operacional.
2. **Pasta virtual montada** (fase 2): o cofre aparece como uma pasta/disco normal no Finder e no gerenciador de arquivos, com arquivos "fantasma" que baixam ao abrir — modelo Google Drive/OneDrive. No Linux, via FUSE; no Mac, via File Provider (o caminho oficial da Apple, exige um componente nativo) ou macFUSE (exige aprovação de extensão do sistema). É a experiência ideal, mas é a parte mais trabalhosa e específica de cada sistema.
3. **Arquivos placeholder na pasta real**: descartado como caminho principal; sem interceptar a abertura pelo sistema, o clique abriria um arquivo vazio/atalho, experiência quebrada.

### Escala honesta
1 PB é o limite teórico do desenho, não uma promessa: limites de ritmo do Telegram, tempo de envio inicial e o risco de a conta ser limitada tornam volumes assim impraticáveis na prática. O que o cache de 10 GB resolve de verdade é o cenário realista de centenas de GB a poucos TB no Telegram com um disco local bem menor. Sincronização continua não sendo backup.

## 18. Interface gráfica, pasta montada e Finder (v0.3.0, 13/12/2026)

Luiz instalou a v0.2.0 e confirmou que funcionou de verdade. Pedidos
seguintes: interface gráfica, integração nativa com o Finder e integração
nativa no Linux — inicialmente com a pasta montada chamada
`cofre-de-hades` nos dois sistemas. Na v0.3.1 Luiz corrigiu: no Mac a
pasta volta a ser `~/CofreDeHades`, como na primeira versão; no Linux
continua `~/cofre-de-hades` (caminho personalizado, inclusive
`/home/cofre-de-hades` com pasta criada via sudo, é aceito nos dois).

### O que foi entregue
- **GUI Tkinter** (`hades gui`) com foco em UI/UX e acessibilidade:
  linguagem simples, estados com ícone+texto, busca com resultado em
  texto, estado vazio amigável, confirmações que distinguem liberar
  espaço de apagar do cofre, navegação completa por teclado com foco
  visível, atalhos documentados (F1), letra ajustável, tema claro/escuro
  de alto contraste e status sempre em texto. View-model separado e
  testado sem janela. Limitação: suporte do Tkinter a leitores de tela é
  limitado e está documentado, não disfarçado.
- **Pasta virtual FUSE/macFUSE** (`hades mount`/`umount`): todos os
  arquivos aparecem; abrir baixa sob demanda para o cache interno;
  escrever/criar/renomear/apagar/mkdir refletem no cofre. Pastas vazias
  passam a existir no cofre (eventos mkdir/rmdir + manifesto).
- **Cache interno separado da montagem**
  (`~/.local/share/cofre-de-hades/cache-files`): sem recursão. No Linux
  a migração copia a pasta antiga `~/CofreDeHades` e a deixa intacta.
  No Mac (v0.3.1), onde o ponto de montagem padrão é o próprio
  `~/CofreDeHades`, ao montar o conteúdo antigo é copiado para o cache
  interno e a pasta antiga é renomeada para
  `~/CofreDeHades-copia-antiga` — nada é apagado automaticamente; se a
  cópia falhar, nada é alterado nem montado.
- **Linux desktop**: item no menu de aplicativos (instalador) e serviço
  systemd do usuário gerado por `hades autostart`, sem ativar sozinho
  (montar ainda pede a senha do cofre).
- **Finder**: macFUSE é o caminho funcional (volume no Finder). File
  Provider nativo exige Swift + Xcode + assinatura/notarização Apple:
  esqueleto em `macos/`, explicitamente não testado. `.app` simples sem
  assinatura gerado por `macos/make-app.sh`.

### Regra de versão
Toda versão publicada leva **tag anotada** (`v0.2.0`, `v0.3.0`, `v0.3.1`, …),
para Luiz identificar cada versão.
