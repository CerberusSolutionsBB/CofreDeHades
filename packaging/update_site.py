"""Atualiza somente o bloco de downloads em gh-pages, sem executar código da branch."""
import base64
import json
import os
import re
import subprocess

VERSION = r"v[0-9]+\.[0-9]+\.[0-9]+"
SUFFIXES = ("macos.zip", "linux-x86_64.tar.gz")


def render(html, release, repo):
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not re.fullmatch(VERSION, tag):
        raise ValueError("Esperada uma versão estável vX.Y.Z")
    assets = {a["name"]: a for a in release["assets"] if a["state"] == "uploaded" and a["size"] > 0}
    start = html.index('id="baixar"')
    end = html.index("</section>", start)
    block = html[start:end]

    def replace_once(pattern, value):
        nonlocal block
        block, count = re.subn(pattern, lambda _: value, block)
        if count != 1:
            raise ValueError(f"Marcação inesperada na seção de downloads: {pattern}")

    replace_once(fr"Versão <strong>{VERSION}</strong>", f"Versão <strong>{tag}</strong>")
    base = f"https://github.com/{repo}/releases/download/"
    for suffix in SUFFIXES:
        name = f"cofre-de-hades-{tag}-{suffix}"
        url = f"{base}{tag}/{name}"
        if name not in assets or assets[name]["browser_download_url"] != url:
            raise ValueError(f"Anexo ausente ou inválido: {name}")
        replace_once(fr'{re.escape(base)}{VERSION}/cofre-de-hades-{VERSION}-{re.escape(suffix)}(?=")', url)
    result = html[:start] + block + html[end:]
    return re.sub(r"    Ao lançar uma versão nova, atualize os dois links abaixo\n[^\n]+ -->",
                  "    Versão e links atualizados por site.yml. -->", result)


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
