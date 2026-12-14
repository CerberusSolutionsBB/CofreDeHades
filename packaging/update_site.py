"""Atualiza somente o bloco de downloads em gh-pages, sem executar código da branch."""
import base64
import json
import os
import re
import subprocess

VERSION = r"v[0-9]+\.[0-9]+\.[0-9]+"
DEB = "ubuntu-amd64.deb"
TAR = "linux-x86_64.tar.gz"
MAC = "macos.zip"


def render(html, release, repo):
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not re.fullmatch(VERSION, tag):
        raise ValueError("Esperada uma versão estável vX.Y.Z")
    assets = {a["name"]: a for a in release["assets"] if a["state"] == "uploaded" and a["size"] > 0}
    base = f"https://github.com/{repo}/releases/download/"

    def download(suffix):
        name = f"cofre-de-hades-{tag}-{suffix}"
        url = f"{base}{tag}/{name}"
        if name not in assets or assets[name]["browser_download_url"] != url:
            raise ValueError(f"Anexo ausente ou inválido: {name}")
        return url

    deb, tar = download(DEB), download(TAR)
    start = html.index('id="baixar"')
    end = html.index("</section>", start)
    block = html[start:end]

    def replace_once(pattern, value):
        nonlocal block
        block, count = re.subn(pattern, lambda _: value, block, flags=re.S)
        if count != 1:
            raise ValueError(f"Marcação inesperada na seção de downloads: {pattern}")

    # A compilação do Mac pode terminar depois da publicação do Linux.
    mac_pattern = fr'{re.escape(base)}({VERSION})/cofre-de-hades-\1-macos\.zip(?=")'
    previous_mac = re.search(mac_pattern, block)
    if not previous_mac:
        raise ValueError("Link anterior do Mac não encontrado")
    mac_tag = previous_mac[1]
    if f"cofre-de-hades-{tag}-{MAC}" in assets:
        replace_once(mac_pattern, download(MAC))
        mac_tag = tag
    replace_once(r'<p class="section__lead reveal">.*?</p>',
                 '<p class="section__lead reveal">Escolha o instalador para o seu computador.</p>')
    replace_once(r'<h3>macOS</h3><p class="download__meta">.*?</p>',
                 f'<h3>macOS</h3><p class="download__meta">{mac_tag} · .zip</p>')
    replace_once(r'<div><h3>(?:Linux|Ubuntu)</h3>.*?</article>', f'''<div><h3>Ubuntu</h3><p class="download__meta">{tag} · .deb · Ubuntu 22.04 ou posterior · x86_64</p></div>
          </div>
          <ol class="download__steps">
            <li>Baixe o arquivo <strong>.deb</strong> sem descompactar.</li>
            <li>Clique com o botão direito e escolha <strong>Abrir com</strong> e o instalador de aplicativos.</li>
            <li>Clique em <strong>Instalar</strong> ou <strong>Atualizar</strong>. No menu de aplicativos, abra o <strong>Cofre de Hades</strong> com o H violeta.</li>
          </ol>
          <a href="{deb}" class="btn btn--primary btn--block">Baixar para Ubuntu (.deb)</a>
          <p class="download__extra"><a href="{tar}">Outras distribuições Linux (.tar.gz)</a> · x86_64 · glibc 2.35+</p>
        </article>''')
    return html[:start] + block + html[end:]


def main():
    repo = os.environ["GITHUB_REPOSITORY"]

    def api(path, method="GET", data=None):
        cmd = ["gh", "api", "--method", method, f"repos/{repo}/{path}"]
        if data:
            cmd.extend(["--input", "-"])
        raw = subprocess.check_output(cmd, input=json.dumps(data).encode() if data else None)
        return json.loads(raw) if raw else None

    release = api("releases/latest")
    page = api("contents/index.html?ref=gh-pages")
    html = base64.b64decode(page["content"]).decode()
    updated = render(html, release, repo)
    tag = release["tag_name"]
    if updated != html:
        api("contents/index.html", "PUT", {
            "message": f"Site: downloads da {tag}", "branch": "gh-pages", "sha": page["sha"],
            "content": base64.b64encode(updated.encode()).decode(),
        })
    # Commits do GITHUB_TOKEN não iniciam a publicação do Pages por conta própria.
    head = api("branches/gh-pages")["commit"]["sha"]
    build = api("pages/builds/latest")
    if build["commit"] != head or build["status"] == "errored":
        api("pages/builds", "POST")
    print(f"Downloads conferidos para {tag}")


if __name__ == "__main__":
    main()
