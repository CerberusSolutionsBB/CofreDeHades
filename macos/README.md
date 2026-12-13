# Cofre de Hades no Mac — Finder

## O que funciona hoje: macFUSE

A pasta `~/cofre-de-hades` montada com `hades mount` aparece no Finder
como volume **Cofre de Hades**. É o caminho funcional da v0.3:

1. Instale o macFUSE gratuito: https://macfuse.github.io/
2. Autorize a extensão em **Ajustes > Privacidade e Segurança** e
   reinicie se ele pedir.
3. Rode `./install.sh` (ele tenta instalar o suporte `mfusepy`).
4. `hades mount` — abra `~/cofre-de-hades` no Finder.
5. `hades umount` para desmontar.

## O que NÃO funciona ainda: File Provider nativo

A integração estilo iCloud (arquivos fantasma no Finder sem volume
montado) usa a API **File Provider** da Apple. Ela exige:

- uma extensão em Swift dentro de um app macOS;
- projeto no **Xcode**, com conta de desenvolvedor Apple;
- **assinatura e notarização** para distribuir/instalar sem alertas;
- uma ponte entre a extensão (Swift) e o motor do Cofre de Hades
  (Python), por exemplo um serviço local falando com o `hades`.

Nada disso pode ser compilado ou testado na máquina Linux onde este
projeto é desenvolvido. Por isso, o que existe aqui é só um **esqueleto
não testado** em `FileProviderExtension/`, para servir de ponto de
partida no Xcode. **Não afirme nem espere que ele funcione como está.**

### Passos para tirar do esqueleto (no Mac, com Xcode)

1. Criar um app macOS novo no Xcode e adicionar o target
   **File Provider Extension**.
2. Substituir os arquivos gerados pelos de `FileProviderExtension/`
   como referência de estrutura (domínio, enumerador, itens).
3. Implementar a ponte com o motor: a extensão pede a lista de itens e
   o conteúdo dos arquivos a um processo local do Cofre de Hades
   (que detém sessão, senha e cache), nunca guardando segredos na
   extensão.
4. Configurar entitlements (`FileProviderExtension.entitlements` é um
   ponto de partida), assinar com seu certificado e notarizar.
5. Testar no Finder: listar, abrir (download sob demanda), editar,
   renomear, apagar e o comportamento offline.

## Atalho de aplicativo (.app simples)

`./make-app.sh` gera `~/Applications/Cofre de Hades.app`, um atalho sem
assinatura que abre a interface gráfica (`hades gui`). Na primeira
abertura o macOS pode bloquear: clique com o botão direito no app e
escolha **Abrir**. Isso é só um atalho — não é a integração File
Provider.
