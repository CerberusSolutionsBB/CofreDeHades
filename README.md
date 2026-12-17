# Cofre de Hades — v1.0.0 (interface OpenCode desktop)

Seus arquivos guardados com criptografia usando o Telegram como
armazenamento, no Linux e no Mac. **Tudo sobe criptografado**: conteúdo,
nomes de arquivo, caminhos, estrutura de pastas e o registro de mudanças.
Quem abrir o grupo no Telegram só vê arquivos com nome aleatório e texto
ilegível.

Na v0.14 você usa do jeito que preferir:

- **Interface gráfica** (`hades gui`): lista simples em português, busca,
  baixar/abrir, fixar, liberar espaço, com foco em acessibilidade.
- **Pasta montada**: `~/cofre-de-hades` no Linux e `~/CofreDeHades` no
  Mac (nome da primeira versão). Todos os arquivos aparecem no
  gerenciador de arquivos — no Mac, no Finder — e baixam só quando você
  abre.
- **Terminal**: todos os comandos das versões anteriores continuam.

**Arquivos sob demanda:** o cofre pode ser muito maior que o disco. Os
arquivos baixados ficam num **cache local interno de até 10 GB**
(configurável); quando enche, os menos usados são liberados e voltam a
ficar só na nuvem — sem apagar nada do Telegram.

## Antes de começar: a conta dedicada

Use uma **conta do Telegram dedicada** só para guardar os arquivos, separada
da sua conta pessoal:

- número próprio e permanente (evite número virtual descartável);
- verificação em duas etapas ativada, com e-mail de recuperação;
- privacidade fechada, sem entrar em grupos nem conversar com ninguém;
- mantenha a linha ativa para a operadora não reciclar o número.

O programa mostra qual conta foi conectada e **pede confirmação de que é a
dedicada antes de criar qualquer coisa**.

## Instalação (Linux e Mac)

### Ubuntu 22.04 ou posterior (Intel e AMD de 64 bits)

Baixe o [.deb no site oficial](https://cerberussolutionsbb.github.io/CofreDeHades/#baixar).
Clique com o botão direito no arquivo e escolha **Abrir com** e o instalador de
aplicativos do Ubuntu. Clique em **Instalar**, confirme a senha do computador
e procure **Cofre de Hades** nos aplicativos. Não extraia o pacote.

Abra o lançador com o **H** violeta. Na primeira abertura, a versão .deb
arquiva o lançador local padrão anterior com a extensão .bak. Lançadores
personalizados são preservados. O comando antigo em ~/.local/bin pode continuar
apontando para a cópia anterior. O novo menu usa /usr/bin/cofre-de-hades.

Em **Configurações → Ubuntu**, crie ou remova o atalho da área de trabalho.
Se o Ubuntu solicitar, clique com o botão direito no atalho e escolha
**Permitir iniciar**. Para atualizar, abra o novo .deb pelo instalador
de aplicativos, confirme a atualização e reabra o Cofre. Para remover o
pacote, use **Desinstalar aplicativo** e confirme a autorização do sistema.
Os dados do usuário são preservados. A exibição na central de aplicativos
depende do suporte da distribuição a pacotes locais e aos metadados AppStream.

### Executável Linux

O pacote Linux x86_64 é compilado no Ubuntu 22.04 com glibc 2.35.
Consulte a versão local com `getconf GNU_LIBC_VERSION`. Extraia o pacote da
[versão mais recente](https://github.com/CerberusSolutionsBB/CofreDeHades/releases/latest)
e execute `./instalar-linux.sh` na pasta extraída. Não é necessário desinstalar
a versão anterior. Para sistemas com glibc mais antiga, use o código-fonte.

### Instalação pelo código-fonte

Pré-requisito: **Python 3.10 ou mais novo**.

- Linux (Debian/Ubuntu): `sudo apt install python3 python3-venv python3-tk`
  e, para a pasta montada, `sudo apt install fuse3 libfuse2`
  (em versões antigas: `sudo apt install fuse libfuse2`).
- Mac: instale um Python atual de https://www.python.org/downloads/
  (já traz a interface gráfica) e, para a pasta no Finder, o
  **macFUSE** gratuito de https://macfuse.github.io/ — autorize a
  extensão em Ajustes > Privacidade e Segurança e reinicie se ele pedir.

```bash
git clone git@github.com:CerberusSolutionsBB/CofreDeHades.git
cd CofreDeHades
./install.sh
```

O instalador cria um ambiente isolado em
`~/.local/share/cofre-de-hades/venv`, instala o programa (tentando também
o suporte à pasta montada), cria o atalho `~/.local/bin/hades` e, no
Linux, um item **Cofre de Hades** no menu de aplicativos que abre a
interface gráfica. A instalação precisa de internet.

## Executável com instalador (sem Python)

Cada versão publicada no GitHub traz, na página da **Release** da tag,
o programa já compilado — não precisa de Python, git nem internet para
instalar (só para baixar):

- **Linux:** baixe `cofre-de-hades-vX.Y.Z-linux-x86_64.tar.gz`,
  descompacte e rode `./instalar-linux.sh`. Ele instala o executável em
  `~/.local/bin` (atalho `hades` no terminal) e cria o item
  **Cofre de Hades** no menu de aplicativos. Para remover:
  `./desinstalar-linux.sh` (seus arquivos e configurações ficam).
- **Mac:** baixe `cofre-de-hades-vX.Y.Z-macos.zip`, descompacte e
  arraste **Cofre de Hades.app** para Aplicativos. Como o aplicativo
  ainda não é assinado/notarizado, na primeira abertura o macOS pode
  avisar: clique com o botão direito no aplicativo e escolha **Abrir**.

A pasta montada continua pedindo o FUSE (Linux) ou macFUSE (Mac) do
sistema, como na instalação pelo código-fonte abaixo. Os executáveis
são compilados automaticamente pelo GitHub Actions a cada tag nova,
depois de rodar a suíte de testes, e a Release traz o `SHA256SUMS.txt`
para conferir o arquivo baixado.

## Primeiro acesso e retorno após sair da conta

Abra **Cofre de Hades** pelo menu de aplicativos. O botão **Como entrar?**
mostra o passo a passo sem precisar abrir o Terminal.

1. No primeiro acesso, clique em **Abrir my.telegram.org** e entre com o
   número da conta dedicada. Acesse **API development tools**, crie um
   aplicativo Desktop ou use o que já cadastrou. Copie **App api_id** e
   **App api_hash** para a janela do Cofre. O programa salva esses dados
   localmente em `~/.config/cofre-de-hades/config.json` com permissão 0600.
2. No Telegram do celular, abra **Configurações → Dispositivos → Conectar
   dispositivo** e leia o QR Code da janela. Ele se renova ao expirar.
   Digite a senha de duas etapas do Telegram caso solicitada.
3. Confirme a conta dedicada. Para um cofre novo, crie a senha e guarde
   o kit de recuperação fora do computador antes de confirmar. Para um
   cofre existente, informe sua senha ou use o kit.
4. Enquanto o Telegram permanecer conectado, basta a senha do cofre.
   Após **Sair do Telegram e encerrar**, reabra o programa e repita o
   login pelo QR Code. O cadastro do aplicativo fica salvo.

O ícone de olho mostra ou oculta apenas o campo ao lado. Os campos de senha começam ocultos.

Nunca compartilhe credenciais, QR Code, senha ou kit de recuperação.
Sem a senha e sem o kit, o acesso ao conteúdo não pode ser recuperado.

### Vindo da v0.2: a pasta antiga

Nas v0.1/v0.2 os arquivos baixados ficavam em `~/CofreDeHades`. Na v0.3
eles ficam num **cache interno**
(`~/.local/share/cofre-de-hades/cache-files`), separado da pasta montada
— assim não há recursão.

- **No Linux**, na primeira execução da v0.3 o conteúdo de
  `~/CofreDeHades` é **copiado** para o cache interno e a pasta antiga
  fica intacta como cópia de segurança. Arquivos novos vão para a pasta
  montada `~/cofre-de-hades` ou pela interface gráfica.
- **No Mac**, a pasta montada volta a se chamar `~/CofreDeHades`, como
  na primeira versão — ou seja, é o mesmo nome da pasta antiga. Ao rodar
  `hades mount`, se `~/CofreDeHades` ainda tem os arquivos da versão
  antiga, o programa **copia** o conteúdo para o cache interno e
  **renomeia** a pasta antiga para `~/CofreDeHades-copia-antiga`
  (nada é apagado), liberando o nome para a pasta virtual. Se a cópia
  falhar, nada é alterado e nada é montado. Depois de conferir que está
  tudo certo, você pode apagar a cópia antiga manualmente.

## Interface gráfica

```bash
hades gui
```

A janela de desbloqueio aparece no centro da tela. Se a senha estiver
incorreta, digite novamente no mesmo campo e pressione Enter.

Desde a v0.21 o visual lembra um aplicativo web: barra superior com a marca,
a busca no centro (Ctrl/⌘+F) e o perfil; barra lateral com as seções
**Navegação**, **Categorias** e **Sistema**; cabeçalho da página com título,
**Nova pasta** e **Enviar arquivos**; e rodapé com o estado da sincronização
e links para **Sobre**, **Novidades** e **Atalhos**.

Desde a v0.22, **Sobre**, **Lixeira** e **Configurações** abrem dentro da
janela principal, como páginas de um site, sem janelas separadas. O item
aberto fica destacado na barra lateral; Backspace ou qualquer item da barra
volta aos arquivos. **Configurações** reúne em seções a aparência (tema e
tamanho da letra), as regras da lixeira, as atualizações, o início com o Mac
e a sessão (encerrar ou sair do Telegram).

A página **Sobre** (barra lateral, botão **?** no topo, rodapé ou menu do
aplicativo no Mac) reúne: o que é o Cofre de Hades, autoria e créditos, o
histórico completo de versões, privacidade e segurança, informações do
sistema para relatar problemas (com botão para copiar) e os atalhos. O
histórico fica em `src/hades/changelog.py`; ao lançar uma versão, acrescente
a entrada no topo de `VERSIONS`.

A janela principal abre maximizada com fonte de 10 pontos. Use **Visualizar**
para ajustar a fonte e o tema. A lista mostra nome, disponibilidade e tamanho.
Clique duas vezes ou pressione Enter para abrir. O painel lateral reúne as
ações do item selecionado e mostra o uso do cache local.

A visualização **Grade** mostra pastas e arquivos em cartões. Imagens locais
compatíveis têm miniaturas, sem baixar arquivos da nuvem. Alterne para
**Lista** para conferir tamanhos e disponibilidade. A barra lateral reúne
arquivos fixados, locais, documentos, imagens, áudio e vídeo de todo o cofre.

Clique em um arquivo ou pasta para ver o painel **Informações**. Ele mostra
o caminho, tamanho e disponibilidade local sem iniciar downloads. Para
pastas, os totais incluem as subpastas. Clique em **ⓘ** junto à busca para mostrar ou ocultar o painel. A seta **←**
volta à pasta anterior. Passe o ponteiro sobre os ícones para ver as dicas.

A busca procura nomes em todo o cofre, inclusive em subpastas e entre arquivos
que estão só na nuvem. Digite parte do nome, com ou sem acentos, ou um trecho
do caminho como `Fotos/Viagem`. Clique em **Limpar** para voltar à pasta atual.

No Finder, arraste arquivos e pastas para a grade ou lista. Solte sobre
uma pasta para copiar diretamente para ela ou na área livre para usar a pasta
aberta. Os originais permanecem no Finder. Arquivos de mesmo nome são
ignorados com aviso. A importação mantém a pasta principal e todas as subpastas,
inclusive vazias. Pastas com o mesmo nome são combinadas. Links simbólicos
e itens ignorados pela sincronização (como `.git` e `.DS_Store`) ficam de fora.
Também é possível usar **Importar pasta** no menu do botão direito.

Clique com o botão direito (ou Control + clique no Mac) em um item para abrir
as ações disponíveis. No menu de arquivos, **Mostrar na pasta** abre o
gerenciador de arquivos na pasta do arquivo já baixado (se ele estiver só na
nuvem, o programa baixa antes). **Propriedades** abre um cartão leve junto ao
clique, que fecha ao clicar fora ou pressionar Esc. Na área livre, o menu
permite adicionar arquivos, criar uma pasta e atualizar a lista.

Para renomear arquivos e pastas, selecione o item e pressione **F2** ou
clique com o botão direito e escolha **Renomear**. Pressione Enter para
confirmar ou Esc para cancelar. A seleção inicial preserva a extensão do arquivo.
Atualize os demais dispositivos para a v0.13 antes de renomear árvores de pastas.

Para mover um arquivo ou uma pasta inteira no cofre, arraste o item sobre outra pasta ou sobre
**Voltar** para subir um nível. O cofre reutiliza o conteúdo já enviado.
Pressione Esc durante o arraste para cancelar.

### Lixeira e exclusão definitiva

**Atualize todos os computadores para a versão 0.11.0 antes de usar a
lixeira.** Clientes anteriores não interpretam os novos eventos. Exclusões
anteriores à atualização e renomeações não são incluídas retroativamente.

- **Mover para a lixeira** remove o item da lista e a cópia gerenciada pelo
  cofre. A interface preserva a árvore de uma pasta em uma única entrada.
  Na pasta montada, o gerenciador pode enviar exclusões individuais.
- Abra **Lixeira** na lateral ou em **Visualizar**. O total é a soma dos
  tamanhos lógicos, incluindo duplicados. **Restaurar** devolve ao caminho
  original. **Restaurar em…** escolhe outra pasta. Arquivos voltam sob
  demanda. Se o destino estiver ocupado, escolha outro local.
- **Configurações** oferece 7, 15, 30, 60 e 90 dias, prazo personalizado
  ou retenção indefinida. O padrão é **30 dias** a partir da exclusão.
  Alterar o prazo afeta os itens existentes em todo o cofre. O aviso nas
  últimas 24 horas aparece no aplicativo em execução. A limpeza acontece
  na primeira sincronização após vencer, inclusive ao reabrir o programa.
- **Excluir definitivamente** e **Esvaziar lixeira** são irreversíveis.
  A confirmação ao esvaziar vem ativada. Pedidos pendentes são repetidos
  durante a sincronização. Um pedido feito sem rede fica no índice local
  até ser publicado. Depois de iniciar a exclusão, não é possível restaurar
  esse item enquanto a verificação estiver pendente.
- **Histórico de exclusões → Ver relatório** mostra a verificação das
  mensagens de conteúdo no grupo, referências preservadas por deduplicação
  e a situação dos caminhos no cache do dispositivo que executou a operação.
  A exclusão não apaga originais importados, cópias externas, histórico de
  metadados criptografados ou arquivos em dispositivos ainda offline. O
  Telegram não permite comprovar eliminação física nos backups internos.
  Evite edições concorrentes durante exclusões definitivas.

### Navegação no Mac

Ao abrir a janela principal, o Cofre usa a aparência clara ou escura do Mac.
O menu **Visualização** permite mudar o tema e o tamanho da letra. Use **⌘1**
para a grade, **⌘2** para a lista, **⌘I** para as informações e **⌘F**
para buscar em todas as pastas. A grade usa os ícones do sistema por extensão,
sem baixar o conteúdo dos arquivos para obter esses ícones.

### Meu perfil e plano

Clique no avatar no canto superior direito para consultar o plano **Gratuito**
do Cofre de Hades, disponível para todos. Edite o nome de exibição, escolha ou
remova uma foto e clique em **Salvar alterações**. O perfil fica criptografado
neste computador, separado por conta. A conta do Telegram permanece intacta.

### Segundo plano e encerramento

Depois de desbloquear, a interface verifica alterações a cada minuto quando
não há outra operação em curso. No Mac, use o menu **Hades** na barra superior
ou **Sessão** na janela.

- **Manter em segundo plano** ou botão vermelho da janela (⌘W) oculta a
  interface e mantém o cofre desbloqueado. Para voltar, use **Hades → Abrir
  Cofre de Hades**. Sem o menu nativo, a janela fica minimizada.
- **Encerrar o Cofre** (⌘Q no Mac) para o aplicativo após a operação em curso.
  No próximo uso, a senha do cofre será solicitada e o login será preservado.
- **Sair do Telegram e encerrar** pede confirmação e desconecta esta instalação.
  Reabra o programa para entrar de novo pelo QR Code. As cópias
  locais permanecem no computador.
- **Sincronizar agora** antecipa a próxima verificação.

No Mac, marque **Iniciar ao entrar no Mac** no menu **Hades** ou em
**Sessão**. Ao entrar na conta do macOS, o Cofre inicia na barra superior,
sem abrir janelas. Escolha **Hades → Desbloquear o cofre** e digite a senha
para iniciar a sincronização. A senha não é salva. Desmarque a opção para
desativar a próxima inicialização. Encerrar o programa não altera a preferência.

### Acessibilidade e atalhos

- **Tudo por teclado**, com foco visível e ordem lógica de tabulação;
  nenhuma ação essencial depende de passar o mouse por cima.
- **Letra ajustável** (botões ou Ctrl++ / Ctrl+-) e **tema claro/escuro
  de alto contraste** (botão na janela).
- Rótulos textuais em todos os botões; progresso, sucesso e erro sempre
  também em texto na barra de status.
- Busca com resultado anunciado em texto e estado vazio amigável.

| Atalho | O que faz |
| --- | --- |
| Ctrl+F | Ir para a busca |
| Ctrl+A | Selecionar todos os itens da lista |
| Ctrl+C / Ctrl+X / Ctrl+V | Copiar / recortar / colar |
| F5 ou Ctrl+R | Atualizar a lista |
| Enter | Abrir a pasta ou baixar e abrir o arquivo |
| Ctrl+D | Baixar para este computador |
| Ctrl+P | Fixar ou desafixar |
| Ctrl+E | Liberar espaço (sem apagar do cofre) |
| Delete | Mover para a lixeira (no Mac, ⌘+Delete) |
| Backspace ou Alt+↑ | Subir uma pasta. Na busca, Backspace apaga texto. |
| Ctrl++ / Ctrl+- | Aumentar / diminuir a letra |
| F1 | Mostrar os atalhos |
| Tab / Shift+Tab | Mover o foco entre os controles |
| Setas ↑ ↓ | Escolher um item da lista |

Limitação honesta: a biblioteca gráfica (Tkinter) tem suporte limitado a
leitores de tela — nem sempre o leitor anuncia os controles. Por isso
todos os rótulos são visíveis em texto e a navegação por teclado é
completa, mas a experiência com leitor de tela pode variar conforme o
sistema.

## Pasta montada (Linux `~/cofre-de-hades`, Mac `~/CofreDeHades`/Finder)

```bash
hades mount            # monta na pasta padrão do sistema e fica ativo
hades umount           # desmonta (ou Ctrl+C no terminal do mount)
```

Com a pasta montada, abra `~/cofre-de-hades` (Linux) ou
`~/CofreDeHades` (Mac) no gerenciador de arquivos — no Mac ela aparece
no Finder como volume **Cofre de Hades**. Todos os
arquivos do cofre aparecem, inclusive os que estão só na nuvem; abrir um
arquivo baixa o conteúdo na hora para o cache interno. Criar, editar,
renomear, mover, criar pasta e apagar ali dentro refletem no cofre
(upload criptografado; apagar gera o registro de exclusão). Arquivos de
sistema como `.DS_Store` são ignorados.

Para montar em outro caminho: `hades mount /caminho/da/pasta` (pasta
vazia e gravável). Para montar direto em `/home/cofre-de-hades` no Linux,
crie a pasta uma vez com administrador:

```bash
sudo mkdir -p /home/cofre-de-hades
sudo chown "$USER" /home/cofre-de-hades
hades mount /home/cofre-de-hades
```

**Montar ao entrar (Linux, opcional):** `hades autostart` cria o serviço
do usuário em `~/.config/systemd/user/cofre-de-hades.service`, **sem
ativar**. Para ativar: `systemctl --user daemon-reload` e
`systemctl --user enable --now cofre-de-hades.service`. Atenção: montar
pede a senha do cofre; enquanto não houver desbloqueio automático pelo
cofre do sistema, o serviço só completa a montagem com você acompanhando
a abertura — por isso ele não é ativado sozinho.

**Mac:** o caminho que funciona hoje é o macFUSE acima. A integração
nativa estilo iCloud (File Provider) exige uma extensão em Swift assinada
e notarizada pela Apple; o esqueleto está em [macos/](macos/README.md),
claramente marcado como **não testado** — não é o caminho funcional
ainda. Com as ferramentas de linha de comando do Xcode e Python framework,
o instalador cria `~/Applications/Cofre de Hades.app`. O comando `hades gui`
e o início automático usam esse aplicativo quando instalado.

## Uso pelo terminal

```bash
hades                     # sincroniza e fica vigiando (Ctrl+C encerra)
hades gui                 # interface gráfica
hades mount [caminho]     # monta a pasta virtual (padrão do sistema)
hades umount [caminho]    # desmonta a pasta virtual
hades autostart           # cria serviço de montagem no login (sem ativar)
hades ls [pasta]          # lista o cofre (inclusive só na nuvem), sem baixar
hades get <caminho>       # baixa para o cache local
hades open <caminho>      # baixa se preciso e abre
hades browse              # navegador interativo no terminal
hades pin <caminho>       # fixa neste computador (baixa e protege)
hades unpin <caminho>     # desafixa
hades evict <caminho>     # libera espaço local SEM apagar do cofre
hades cache               # limite, uso e estados do cache
hades config cache-limit 10GB
hades config part-size 32MiB
hades update              # verifica se há versão nova (só avisa)
hades config update-check off   # desliga a verificação automática
hades status              # estado local, sem conectar
hades logout              # apaga a sessão local do Telegram
```

### Estados de cada arquivo

- **só na nuvem** — existe no cofre, não ocupa disco neste computador;
- **em cache / neste computador** — baixado, pode ser liberado quando o
  cache encher (menos usados primeiro);
- **fixado** — sempre neste computador; se mudar no outro, a nova versão
  baixa sozinha;
- **sujo/pendente** — alterado localmente, ainda não enviado; nunca é
  liberado automaticamente.

> ⚠️ **Liberar espaço ≠ apagar.** Liberar espaço (`hades evict`, botão na
> interface) só tira a cópia deste computador; o arquivo continua no
> cofre. Apagar na pasta montada, na interface ou manualmente do cache
> move o item para a lixeira na sincronização.

Arquivos são enviados em **partes de 32 MiB** (configurável); um arquivo
grande vira várias mensagens e o programa respeita o ritmo do Telegram
(flood wait). Se o mesmo arquivo for editado nos dois computadores ao
mesmo tempo, as duas versões são guardadas (cópia “(conflito …)”).

## Atualizações

Cada versão do Cofre de Hades é publicada no GitHub do projeto
(<https://github.com/CerberusSolutionsBB/CofreDeHades>), sempre com a
sua tag (`v0.15.0`, `v0.15.0`, …) e, quando houver executável pronto,
como anexo da Release daquela tag.

O programa percebe que existe versão nova **perguntando ao GitHub**:
ao abrir a interface gráfica, no máximo **uma vez por dia**, ele
consulta a Release mais recente (ou, enquanto não houver Release
publicada, a tag de versão mais recente; se a API do GitHub estiver
limitada, lista as tags pelo protocolo do Git) e compara com a versão
instalada. Se houver uma maior, aparece um aviso na janela — *“Nova
versão disponível”* — com **Ver novidades** (abre a página da versão
no navegador) e **Agora não** (não avisa de novo sobre aquela versão).

- Verificar na hora: botão **Verificar atualizações** na interface
  (ou no menu Visualizar) ou `hades update` no terminal. O comando
  sai com código `0` se já estiver na mais recente, `3` se houver
  atualização e `2` se não der para verificar.
- Desligar a verificação automática: caixa “Verificar atualização ao
  abrir” na interface ou `hades config update-check off`
  (`on` religa). A verificação manual continua funcionando.
- Sem rede, a verificação automática fica em silêncio e nunca trava
  a abertura do programa.
- **Baixar e instalar continua com a sua confirmação**, de propósito:
  o programa só avisa e abre o link, nunca troca a própria versão
  sozinho no meio de uma sincronização. Para atualizar, baixe o
  executável novo da Release e rode o instalador de novo (ou, pelo
  código-fonte, `git pull` e `./install.sh`).

## Como funciona (resumo)

- **Supergrupo privado com tópicos** de nome opaco; o tópico `_sistema`
  guarda cabeçalho do cofre, eventos e manifesto — tudo criptografado,
  exceto o cabeçalho, que só contém chaves embrulhadas.
- **Criptografia**: chave-mestra protegida pela sua senha (Argon2id) e
  pelo kit de recuperação; cada arquivo tem chave própria e AES-256-GCM
  em blocos autenticados. Deduplicação por hash só dentro do metadado
  criptografado.
- **Índice local** criptografado em
  `~/.local/share/cofre-de-hades/index.enc` (0600); **cache interno** em
  `~/.local/share/cofre-de-hades/cache-files`; **sessão e configuração**
  em `~/.config/cofre-de-hades/` (0600). A sessão equivale a estar logado
  na conta dedicada: proteja seu usuário e revise “Dispositivos
  conectados” no Telegram de vez em quando.

O que vaza para quem vir o grupo: quantidade de arquivos, tamanho
aproximado e horários. Conteúdo, nomes e estrutura, não.

## Limitações honestas desta versão

- **Finder nativo (File Provider) é só esqueleto** em `macos/`, não
  testado; o funcional no Mac é macFUSE. A montagem real (Linux e Mac)
  ainda precisa do seu teste na sua máquina.
- **Senha do cofre a cada abertura** (GUI, mount e comandos); desbloqueio
  automático pelo cofre do sistema é fase futura — por isso o autostart
  não é ativado sozinho.
- **Leitor de tela**: suporte do Tkinter é limitado (ver Acessibilidade).
- **Manifesto/índice inteiros** em JSON criptografado: milhões de
  arquivos exigiriam fatiar por pasta e SQLCipher.
- **Permissões/atributos** não são preservados; links simbólicos não são
  seguidos; renomear não preserva histórico de versões.
- **Envios sem fila persistida**: fechar no meio de um envio reconcilia na
  próxima abertura e pode deixar blob órfão inofensivo.
- **Polling** de eventos a cada 15 segundos no modo vigia; a GUI
  sincroniza a cada minuto enquanto desbloqueada.
- **Muitos arquivos pequenos / volumes gigantes** esbarram nos limites
  práticos do Telegram (flood wait), mesmo com o cache.
- **Sincronização não é backup**: apagar errado sincroniza o erro. O
  Telegram não garante esse armazenamento; conta ou grupo apagados,
  arquivos se vão.

## Problemas comuns

- **`hades: command not found`** — `~/.local/bin` fora do PATH; siga a
  instrução do instalador ou rode `~/.local/bin/hades`.
- **Interface gráfica não abre** — falta Tkinter: Linux
  `sudo apt install python3-tk`; Mac, Python de python.org ou
  `brew install python-tk`. O programa mostra essa orientação.
- **Pasta não monta** — falta FUSE/macFUSE ou o suporte no programa; a
  mensagem de erro traz os comandos. Confira também se a pasta de
  montagem está vazia e se nenhum programa está usando arquivos dela ao
  desmontar.
- **QR code não lê / expira** — confira se a conta
  ativa no app é a dedicada; um QR novo é gerado a cada expiração.
- **Esqueci a senha do cofre** — clique em **Usar kit de recuperação** e digite o
  kit de recuperação. Sem senha e sem kit, não há recuperação.
- **Flood wait** — o Telegram pediu para esperar; o programa aguarda e
  continua sozinho.

## Desinstalar

```bash
hades umount   # se estiver montado
rm -rf ~/.local/share/cofre-de-hades ~/.local/bin/hades
rm -rf ~/.config/cofre-de-hades
rm -f ~/.local/share/applications/cofre-de-hades.desktop
```

Isso não apaga o grupo nem os arquivos no Telegram, nem a pasta antiga
`~/CofreDeHades` (no Mac, nem a `~/CofreDeHades-copia-antiga`).

## Desenvolvimento

```bash
python3 -m venv .venv && .venv/bin/pip install -e . pytest
.venv/bin/python -m pytest
```

Testes sem rede e sem conta real: criptografia, motor com gateway falso,
cache LRU, view-model da interface (textos/estados/atalhos/acessibilidade)
e operações da pasta virtual (listar, ler com download sob demanda,
escrever, renomear, apagar, criar pasta) sem montar de verdade.

O desenho completo está em [docs/DESENHO.md](docs/DESENHO.md). Toda
versão publicada tem tag anotada (`v0.2.0`, `v0.3.0`, `v0.3.1`, …).
