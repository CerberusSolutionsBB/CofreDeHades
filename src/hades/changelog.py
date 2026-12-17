"""Sobre o Cofre de Hades: autoria, descrição e histórico de versões.

Fonte única para a janela "Sobre" e para o comando de novidades. Ao lançar
uma versão, acrescente a entrada no topo de VERSIONS.
"""
from __future__ import annotations

APP_NAME = "Cofre de Hades"
TAGLINE = "Sua pasta na nuvem, criptografada, usando o Telegram como armazenamento."
AUTHOR = "Luiz Lins"
ORGANIZATION = "Cerberus Solutions"
REPOSITORY_URL = "https://github.com/CerberusSolutionsBB/CofreDeHades"
RELEASES_URL = REPOSITORY_URL + "/releases"
ISSUES_URL = REPOSITORY_URL + "/issues"
YEAR = 2026

ABOUT = (
    "O Cofre de Hades sincroniza uma pasta entre seus computadores Linux e Mac, "
    "como Google Drive, OneDrive ou Mega, mas guarda tudo em um grupo privado do "
    "Telegram de uma conta dedicada. Antes de sair do computador, cada arquivo é "
    "criptografado: conteúdo, nomes e estrutura de pastas. Quem abrir o grupo — "
    "ou vazar a conta — vê apenas dados embaralhados."
)

NAME_STORY = (
    "Na mitologia grega, Hades é o senhor do mundo subterrâneo e das riquezas "
    "guardadas debaixo da terra; quem vigia a entrada é o Cérbero. O nome segue o "
    "tema da Cerberus Solutions."
)

FEATURES = [
    ("Criptografia de ponta a ponta",
     "Conteúdo, nomes e pastas são cifrados no seu computador. A chave nunca sai dele."),
    ("Arquivos sob demanda",
     "Tudo aparece na lista, mas só é baixado quando você abre. Fixe o que quer offline."),
    ("Sincronização automática",
     "Mudanças viajam entre os dispositivos a cada minuto, inclusive em segundo plano."),
    ("Lixeira com prazo",
     "Itens apagados ficam 30 dias (ajustável) e a exclusão definitiva é verificada."),
    ("Kit de recuperação",
     "Um código guardado fora do computador abre o cofre se você esquecer a senha."),
    ("Acessível",
     "Tudo funciona pelo teclado, com letra ajustável e tema claro/escuro de alto contraste."),
]

PRIVACY = [
    "O Telegram recebe apenas blocos criptografados; nada sobe em texto puro.",
    "A senha do cofre não é enviada a lugar nenhum; ela só deriva a chave (Argon2id).",
    "Nome e foto do perfil ficam apenas neste computador.",
    "A verificação de atualização consulta só o GitHub e pode ser desligada.",
    "Não há telemetria, anúncios nem coleta de dados.",
]

TECHNOLOGIES = [
    ("Python", "linguagem do aplicativo"),
    ("Tkinter / Tk", "interface gráfica"),
    ("Telethon", "conexão com o Telegram (MTProto)"),
    ("cryptography", "AES-256-GCM e utilitários de criptografia"),
    ("argon2-cffi", "derivação da chave a partir da senha"),
    ("watchdog", "detecção de mudanças na pasta"),
    ("Pillow e qrcode", "miniaturas, ícones e QR Code de login"),
    ("tkinterdnd2", "arrastar e soltar arquivos do sistema"),
    ("mfusepy / macFUSE", "pasta montada no Linux e no Mac (opcional)"),
]

# (versão, data, título, [mudanças])
VERSIONS = [
    ("1.0.0", "17/12/2026", "Design OpenCode desktop monocromático", [
        "Tema monocromático inspirado em terminais (Terminal Mono).",
        "Fonte 9pt uniforme, negrito para destaque.",
        "Contraste total na tela de acesso: fundo preto puro, inputs com borda visível.",
        "Botões legíveis contra fundo preto, textos e inputs simétricos.",
        "Design flat sem degradês, sombras ou cores vibrantes.",
    ]),
    ("0.26.0", "14/12/2026", "Integração com o Ubuntu", [
        "Ícone próprio, metadados AppStream e migração de lançadores antigos.",
        "Atalho opcional na área de trabalho, atualização e remoção pela interface.",
    ]),
    ("0.25.0", "14/12/2026", "Instalador para Ubuntu", [
        "Pacote .deb para Ubuntu 22.04 ou posterior em computadores x86_64.",
        "Instalação gráfica com atalho no menu de aplicativos.",
    ]),
    ("0.24.2", "14/12/2026", "Abertura no Linux", [
        "Verifica a janela de acesso sem depender da codificação do título no X11.",
    ]),
    ("0.24.1", "14/12/2026", "Compatibilidade do executável Linux", [
        "Inclui os módulos do Pillow necessários à tela de acesso.",
        "Compila e testa o executável no Ubuntu 22.04 com glibc 2.35.",
    ]),
    ("0.24.0", "14/12/2026", "Menu lateral mais compacto", [
        "Barra lateral com menos espaçamento: itens de navegação e ações "
        "mais juntos, sem mudar o conteúdo nem a ordem.",
        "Botões de navegação e do item selecionado mais finos para ver mais "
        "arquivos na mesma janela.",
    ]),
    ("0.23.0", "14/12/2026", "Mostrar na pasta e Propriedades aviso leve", [
        "Menu de contexto com \"Mostrar na pasta\": abre o gerenciador de "
        "arquivos na pasta do arquivo baixado (baixa antes se estiver só na nuvem).",
        "Propriedades virou um cartão leve junto ao clique: fecha ao clicar fora "
        "ou pressionar Esc, sem bloquear a janela principal.",
        "Correção no empacotamento do instalador do macOS para as Releases.",
    ]),
    ("0.22.0", "14/12/2026", "Sobre, Lixeira e Configurações dentro do aplicativo", [
        "Sobre, Lixeira e Configurações abrem como páginas da janela principal, "
        "sem janelas separadas, como rotas de um site.",
        "Nova página Configurações em seções: Aparência (tema e letra), Lixeira, "
        "Atualizações, Inicialização (Mac) e Sessão.",
        "O item aberto fica destacado na barra lateral; Backspace ou qualquer item "
        "da barra volta aos arquivos.",
        "Atalhos de arquivos (Delete, copiar, colar…) ficam desativados nas páginas internas.",
    ]),
    ("0.21.0", "13/12/2026", "Visual de aplicação web e página Sobre", [
        "Nova identidade visual inspirada em painéis web: barra superior com marca, "
        "busca central e botões arredondados.",
        "Arquivos em cartões com borda, barra lateral com seções e cartão de armazenamento.",
        "Rodapé com links para Sobre, Novidades e Atalhos.",
        "Nova janela Sobre com descrição, autoria, histórico de versões, privacidade, "
        "tecnologias e informações do sistema para suporte.",
        "Lixeira, perfil, acesso e renomear seguem o mesmo visual.",
    ]),
    ("0.20.3", "13/12/2026", "Destaque laranja para atualizações", [
        "Aviso de nova versão em faixa laranja com ícone, mais fácil de notar.",
    ]),
    ("0.20.2", "13/12/2026", "Barra inferior unificada", [
        "Barra inferior com fonte única e informações alinhadas.",
    ]),
    ("0.20.1", "13/12/2026", "Mais contraste", [
        "Aumento de contraste em textos e controles.",
        "Controle de mostrar/ocultar senha mais visível.",
    ]),
    ("0.20.0", "13/12/2026", "Navegação com ícones do macOS", [
        "Barra lateral e barra de ferramentas com ícones do sistema no Mac.",
    ]),
    ("0.19.0", "13/12/2026", "Perfil local", [
        "Avatar e nome de exibição editáveis, guardados só neste computador.",
        "Indicação do plano Gratuito.",
    ]),
    ("0.18.1", "13/12/2026", "Cursor de mão", [
        "Cursor de mão em links e controles clicáveis.",
    ]),
    ("0.18.0", "13/12/2026", "Arrastar pastas", [
        "Arraste de pastas para dentro de outras pastas.",
        "Botão para mostrar ou ocultar senhas ao digitar.",
    ]),
    ("0.17.0", "13/12/2026", "Atalho para a lixeira", [
        "Tecla Delete move para a lixeira.",
        "Clicar em área vazia desfaz a seleção.",
    ]),
    ("0.16.0", "13/12/2026", "Seleção múltipla e área de transferência", [
        "Selecionar tudo (Ctrl+A), copiar, recortar e colar.",
        "Menu de contexto completo.",
    ]),
    ("0.15.0", "13/12/2026", "Instaladores", [
        "Executável com instalador para Linux e Mac.",
        "Publicação automática de Releases no GitHub.",
    ]),
    ("0.14.1", "13/12/2026", "Verificador mais resistente", [
        "Quando a API do GitHub limita consultas, a verificação usa as tags do Git.",
    ]),
    ("0.14.0", "13/12/2026", "Verificador de atualização", [
        "Consulta a versão mais recente no GitHub e avisa na janela e no terminal.",
        "No máximo uma vez por dia, desligável e silenciosa sem rede.",
    ]),
    ("0.13.0", "13/12/2026", "Renomear", [
        "Renomear arquivos e pastas pelo menu ou pela tecla F2.",
    ]),
    ("0.12.0", "13/12/2026", "Primeiro acesso pela interface", [
        "Configuração inicial, login por QR Code e recuperação sem usar o terminal.",
    ]),
    ("0.11.0", "13/12/2026", "Lixeira sincronizada", [
        "Lixeira compartilhada entre dispositivos com retenção de 30 dias.",
        "Exclusão definitiva verificada e histórico de exclusões.",
    ]),
    ("0.10.2", "13/12/2026", "Dicas e painéis recolhíveis", [
        "Ícones com dicas, painéis recolhíveis e descrição do armazenamento.",
    ]),
    ("0.10.1", "13/12/2026", "Nome no macOS", [
        "O aplicativo aparece com o próprio nome no macOS.",
    ]),
    ("0.10.0", "13/12/2026", "Painel de informações", [
        "Painel lateral com detalhes de arquivos e pastas.",
    ]),
    ("0.9.0", "13/12/2026", "Início com o Mac", [
        "Opção de iniciar em segundo plano ao entrar no macOS.",
    ]),
    ("0.8.0", "13/12/2026", "Segundo plano", [
        "Sincronização em segundo plano, menu na barra do Mac e saída da conta.",
    ]),
    ("0.7.0", "13/12/2026", "Importar pastas", [
        "Importa pastas do Finder preservando subpastas e arquivos.",
    ]),
    ("0.6.0", "13/12/2026", "Arrastar do Finder", [
        "Importação por arraste do Finder e menus de contexto.",
    ]),
    ("0.5.0", "13/12/2026", "Grade de arquivos", [
        "Visualização em grade, miniaturas locais e filtros laterais.",
    ]),
    ("0.4.2", "13/12/2026", "Versão visível", [
        "Exibe a versão nas janelas de desbloqueio e de arquivos.",
    ]),
    ("0.4.1", "13/12/2026", "Busca global", [
        "Busca em todo o cofre e navegação com Backspace.",
    ]),
    ("0.4.0", "13/12/2026", "Janela maximizada", [
        "Interface maximizada, arraste de arquivos e nova tentativa de desbloqueio.",
    ]),
    ("0.3.1", "13/12/2026", "Pasta no Mac", [
        "No Mac a pasta volta a ser ~/CofreDeHades, migrando a antiga sem apagar nada.",
    ]),
    ("0.3.0", "13/12/2026", "Interface gráfica", [
        "Primeira interface gráfica acessível (teclado, atalhos, letra ajustável, alto contraste).",
        "Pasta montada com download sob demanda (FUSE no Linux, macFUSE no Mac).",
    ]),
    ("0.2.0", "13/12/2026", "Primeira versão", [
        "Sincronização criptografada via Telegram com cache local de 10 GB.",
        "Login por QR Code e arquivos sob demanda.",
    ]),
]


def changes_for(version: str) -> list[str]:
    for number, _date, _title, items in VERSIONS:
        if number == version:
            return items
    return []
