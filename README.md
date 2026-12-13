# Cofre de Hades — v0.2 (arquivos sob demanda, cache de 10 GB)

Sincronização automática da pasta `~/CofreDeHades` entre Linux e Mac,
usando o Telegram como armazenamento. **Tudo sobe criptografado**: conteúdo,
nomes de arquivo, caminhos, estrutura de pastas e o registro de mudanças.
Quem abrir o grupo no Telegram só vê arquivos com nome aleatório e texto
ilegível.

Programa de terminal, sem janela gráfica ainda. Ele instala, você lê um
QR code com o celular, define a senha do cofre e a sincronização começa.

**Arquivos sob demanda:** o programa mostra tudo que existe no cofre, mas
só baixa o que você pedir (`hades get`, `hades open`, `hades pin` ou o
navegador `hades browse`). Os arquivos baixados ficam num **cache local
de até 10 GB** (configurável); quando o cache enche, os menos usados são
despejados e voltam a ficar só na nuvem — sem apagar nada do Telegram.
Assim o cofre pode ser muito maior que o disco do computador.

## Antes de começar: a conta dedicada

Use uma **conta do Telegram dedicada** só para guardar os arquivos, separada
da sua conta pessoal:

- número próprio e permanente (evite número virtual descartável: se o número
  for perdido ou reciclado pela operadora, a conta vai junto);
- verificação em duas etapas ativada, com e-mail de recuperação;
- privacidade fechada (ninguém encontra pelo número), sem entrar em grupos
  nem conversar com ninguém nessa conta;
- mantenha a linha ativa para a operadora não reciclar o número.

Se você já tem uma conta separada para isso, ótimo. O programa mostra qual
conta foi conectada e **pede confirmação de que é a dedicada antes de criar
qualquer coisa** — se você escanear o QR com a conta errada, ele para e
orienta trocar de conta no app.

## Instalação (Linux e Mac)

Pré-requisito: **Python 3.10 ou mais novo**.

- Linux (Debian/Ubuntu): `sudo apt install python3 python3-venv`
- Mac: o `python3` do sistema costuma ser antigo; instale um atual de
  https://www.python.org/downloads/ ou com `brew install python`.

Descompacte o pacote, entre na pasta e rode o instalador:

```bash
unzip cofre-de-hades-v0.2-cache-10gb.zip
cd cofre-de-hades
./install.sh
```

O instalador cria um ambiente isolado em
`~/.local/share/cofre-de-hades/venv`, instala o programa e cria o atalho
`~/.local/bin/hades`. Se `~/.local/bin` não estiver no seu PATH (comum no
Mac), ele avisa e mostra a linha para adicionar ao `~/.zshrc` (Mac) ou
`~/.bashrc` (Linux). A instalação precisa de internet para baixar as
dependências (Telethon, watchdog, cryptography, argon2-cffi, qrcode).

## Primeira execução

```bash
hades
```

Na primeira vez, o programa guia você por quatro passos:

1. **Credenciais de aplicativo (uma única vez).** O QR code substitui
   telefone e código de login, mas o Telegram exige que todo programa se
   identifique com um `api_id`/`api_hash` próprios. O programa explica na
   tela: abra https://my.telegram.org, entre com o número da **conta
   dedicada**, clique em "API development tools", crie um aplicativo
   (nome: Cofre de Hades; plataforma: Desktop) e cole o `api_id` e o
   `api_hash` no terminal. Eles ficam salvos só no seu computador, em
   `~/.config/cofre-de-hades/config.json`, com permissão restrita (0600).
2. **Login por QR code.** O programa mostra um QR code no terminal. No
   celular, com a **conta dedicada ativa** no app do Telegram, vá em
   **Configurações > Dispositivos > Conectar dispositivo** e aponte a câmera.
   Se a conta tiver verificação em duas etapas, o programa pede essa senha
   no terminal. Se o QR expirar, ele gera outro automaticamente.
3. **Confirmação da conta.** O programa mostra o nome/@username conectado e
   pergunta se é a conta dedicada. Só depois do "sim" ele cria (ou reutiliza)
   o supergrupo privado **"Cofre de Hades"** com tópicos e o tópico
   `_sistema`.
4. **Senha do cofre e kit de recuperação.** Você define a senha que protege
   a chave de criptografia (mínimo 10 caracteres) e recebe um **kit de
   recuperação** para guardar fora do computador. O programa só envia o
   primeiro arquivo depois que você confirmar que guardou o kit.

> ⚠️ **Sem a senha do cofre e sem o kit de recuperação, ninguém recupera os
> arquivos** — nem o Telegram, nem suporte nenhum. É o preço da privacidade
> de verdade. Guarde os dois bem, e nunca envie senhas, códigos ou o kit por
> chat para ninguém.

Depois disso, a pasta `~/CofreDeHades` é criada (se já tiver arquivos, o
programa pergunta antes de enviar) e a sincronização começa: ele envia o que
está na pasta, registra o que já estiver no cofre como **só na nuvem**
(sem baixar) e fica vigiando mudanças. **Ctrl+C** encerra limpo.

No segundo computador, instale e rode `hades` do mesmo jeito: mesmo
`api_id`/`api_hash`, QR com a mesma conta dedicada, mesma senha do cofre.
Ele reconhece o grupo e o cofre existentes, reconstrói o índice a partir do
manifesto criptografado e você enxerga tudo com `hades ls` — baixando só o
que clicar, dentro do cache de 10 GB.

## Uso no dia a dia

```bash
hades                     # sincroniza e fica vigiando (Ctrl+C encerra)
hades run --once          # sincroniza uma vez e sai
hades ls                  # lista o cofre (inclusive só na nuvem), sem baixar
hades ls Documentos       # lista uma pasta do cofre
hades get Documentos/contrato.pdf   # baixa para o cache local
hades open Documentos/contrato.pdf  # baixa se preciso e abre
hades browse              # navegador interativo no terminal
hades pin Fotos           # fixa pasta/arquivo neste computador (baixa e protege)
hades unpin Fotos         # desafixa
hades evict Fotos/video.mp4  # libera espaço local SEM apagar do cofre
hades cache               # limite, uso e estados do cache
hades config cache-limit 10GB   # muda o limite do cache (ex.: 500MB)
hades config part-size 32MiB    # tamanho das partes novas no Telegram
hades status              # mostra o estado local, sem conectar
hades logout              # apaga a sessão local (próxima vez lê QR de novo)
hades --help              # ajuda
```

Os comandos `ls`, `get`, `open`, `browse`, `pin`, `unpin`, `evict` e
`cache` conectam, pedem a senha do cofre e sincronizam os metadados antes
de agir (alterações locais sobem; arquivos remotos novos **não** descem
sozinhos).

### Estados de cada arquivo

- **só na nuvem** — existe no cofre, não ocupa disco neste computador;
- **em cache** — baixado para `~/CofreDeHades`, pode ser despejado quando
  o cache encher (os menos usados primeiro);
- **fixado** — sempre neste computador; nunca é despejado automaticamente
  e, se mudar no outro computador, a nova versão baixa sozinha;
- **sujo/pendente** — alterado localmente, ainda não enviado; nunca é
  despejado.

Se um arquivo em cache (não fixado) mudar no outro computador, a cópia
local velha é despejada na sincronização — ela nunca fica fingindo ser a
atual — e a nova versão baixa no próximo `hades get`/`open`. Arquivo
maior que o limite do cache baixa e fica como exceção, com aviso, até
você despejar manualmente com `hades evict`.

> ⚠️ **Apagar manualmente um arquivo em cache da pasta `~/CofreDeHades`
> apaga o arquivo do cofre** (sincroniza a exclusão para os outros
> computadores). Para só liberar espaço neste computador, use
> `hades evict <caminho>` ou a opção de despejar no `hades browse` — isso
> nunca apaga do Telegram.

Coloque arquivos dentro de `~/CofreDeHades` (com quantas subpastas quiser):
está dentro, sincroniza; está fora, não. Renomear, mover e apagar também
sincronizam. Se o mesmo arquivo for editado nos dois computadores ao mesmo
tempo, o programa guarda as duas versões — a local vira
`arquivo (conflito AAAA-MM-DD HHhMM).ext` — e avisa no terminal. Apagar um
arquivo gera um registro de exclusão, mas o conteúdo criptografado continua
no Telegram (lixeira lógica; a limpeza definitiva é de uma fase futura).

Arquivos são enviados em **partes de 32 MiB** (configurável), para abertura
rápida sob demanda; um arquivo grande vira várias mensagens e o programa
respeita o ritmo que o Telegram impuser (flood wait). Partes antigas,
maiores, continuam legíveis. Arquivos temporários, `.DS_Store` e pastas
`.git` são ignorados. Links simbólicos não são seguidos.

## Como funciona (resumo)

- Um **supergrupo privado com tópicos**: cada pasta de primeiro nível vira um
  tópico com nome opaco (`cofre-7f3a`); o mapa tópico ↔ pasta só existe
  dentro dos metadados criptografados. O tópico `_sistema` guarda o
  cabeçalho do cofre, os eventos de mudança e o manifesto — tudo
  criptografado, exceto o cabeçalho, que só contém chaves embrulhadas.
- **Criptografia**: chave-mestra aleatória protegida pela sua senha
  (Argon2id) e pelo kit de recuperação; cada arquivo tem chave própria e é
  cifrado com AES-256-GCM em blocos autenticados e amarrados à posição —
  bloco adulterado, reordenado ou truncado é detectado antes de entregar o
  arquivo. Conteúdo repetido não sobe duas vezes (deduplicação por hash,
  que só existe dentro do metadado criptografado).
- **Índice local** criptografado em `~/.local/share/cofre-de-hades/index.enc`
  (0600). É cache: se for apagado, é reconstruído do manifesto + eventos.
- **Sessão e configuração** em `~/.config/cofre-de-hades/`, com permissão
  0600. A sessão equivale a estar logado na conta dedicada: proteja seu
  usuário do computador e revise "Dispositivos conectados" no Telegram de
  vez em quando.

O que ainda vaza para quem vir o grupo ou o tráfego: quantidade de arquivos,
tamanho aproximado de cada um e horários de atividade. Conteúdo, nomes e
estrutura, não.

## Limitações honestas desta versão

- **Sem janela gráfica e sem pasta virtual**: o "clicar" é pelo terminal
  (`get`/`open`/`browse`); a pasta fantasma no Finder/gerenciador de
  arquivos (FUSE no Linux, File Provider no Mac) é uma fase futura. A
  senha do cofre é pedida a cada abertura (o desbloqueio automático pelo
  cofre do sistema também é fase futura).
- **Manifesto ainda inteiro**: o índice de metadados é carregado de uma
  vez; com milhões de arquivos ele precisará ser fatiado por pasta. O
  cache resolve o conteúdo, não um índice infinito.
- **Índice em JSON criptografado**, não SQLCipher (fase 1). Funciona, mas
  não foi feito para dezenas de milhares de arquivos.
- **Pastas vazias não sincronizam** (só arquivos); permissões e atributos
  estendidos não são preservados.
- **Renomear** é tratado como apagar + criar (com deduplicação, o conteúdo
  não sobe de novo, mas o histórico de versões não acompanha o nome).
- **Sem fila persistida de operações**: se fechar no meio de um envio, na
  próxima abertura ele reconcilia pelo estado da pasta e dos eventos; um
  blob enviado sem evento correspondente vira lixo inofensivo no grupo.
- **Polling** de eventos remotos a cada 15 segundos (ajustável com
  `--poll`), e a listagem inicial varre o histórico do grupo — com muitos
  arquivos, a abertura pode demorar.
- **Muitos arquivos pequenos** geram muitas mensagens; o programa respeita o
  ritmo que o Telegram impuser (flood wait), mas a primeira sincronização de
  uma pasta gigante pode levar bastante tempo. Volumes gigantes (centenas
  de GB ou mais) esbarram nesses limites na prática, mesmo com o cache.
- **Sincronização não é backup**: apagar errado sincroniza o erro. Mantenha
  cópia do que é crítico fora do cofre. O Telegram não foi feito para ser um
  Drive e não garante esse armazenamento; se a conta ou o grupo forem
  apagados, os arquivos se vão.

## Problemas comuns

- **`hades: command not found`** — `~/.local/bin` fora do PATH; siga a
  instrução que o instalador imprimiu, ou rode `~/.local/bin/hades`.
- **QR code não lê / expira** — aumente a janela do terminal, diminua o
  zoom da fonte se o desenho quebrar, e confira se a conta ativa no app é a
  dedicada. O programa gera um QR novo a cada expiração.
- **Escaneei com a conta pessoal** — responda "não" na confirmação; o
  programa não cria nada e oferece apagar a sessão local. Troque de conta no
  app e rode `hades` de novo.
- **Esqueci a senha do cofre** — na abertura, aperte Enter na senha e digite
  o kit de recuperação. Sem senha e sem kit, não há recuperação.
- **Python antigo no Mac** — instale Python atual (python.org ou Homebrew) e
  rode `./install.sh` de novo; ele é idempotente.
- **Flood wait** — o Telegram pediu para esperar; o programa aguarda o tempo
  indicado e continua sozinho.

## Desinstalar

```bash
rm -rf ~/.local/share/cofre-de-hades ~/.local/bin/hades
rm -rf ~/.config/cofre-de-hades   # sessão, configuração e credenciais locais
```

Isso não apaga o grupo nem os arquivos no Telegram, nem a pasta
`~/CofreDeHades`. Para encerrar a sessão remotamente, use
Configurações > Dispositivos no app do Telegram da conta dedicada.

## Desenvolvimento

```bash
python3 -m venv .venv && .venv/bin/pip install -e . pytest
.venv/bin/python -m pytest
```

Os testes rodam sem rede e sem conta real: criptografia, envelope,
scanner e o motor de sincronização com um gateway falso (dois
"computadores" compartilhando um Telegram de mentira), incluindo conflito,
exclusão, deduplicação, arquivo dividido em partes, download sob demanda,
cache LRU com fixados/sujos protegidos, despejo sem exclusão e migração
do índice/configuração da v0.1.

O desenho completo do projeto está em [docs/DESENHO.md](docs/DESENHO.md).
