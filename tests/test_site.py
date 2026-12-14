import runpy
from pathlib import Path

import pytest

site = runpy.run_path(str(Path(__file__).parents[1] / "packaging" / "update_site.py"))
repo = "owner/project"


def release(tag):
    assets = []
    for suffix in ("macos.zip", "linux-x86_64.tar.gz", "ubuntu-amd64.deb"):
        name = f"cofre-de-hades-{tag}-{suffix}"
        url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
        assets.append(dict(name=name, browser_download_url=url, state="uploaded", size=100))
    return dict(tag_name=tag, assets=assets, draft=False, prerelease=False)


def page():
    mac = release("v0.24.0")["assets"][0]["browser_download_url"]
    return f'''<section id="baixar"><p class="section__lead reveal">Versão antiga</p>
    <article><h3>macOS</h3><p class="download__meta">.zip</p><a href="{mac}"></a></article>
    <article><div><div><h3>Linux</h3></div></div>instalar-linux.sh</article>
    </section>Histórico v0.24.0'''


def test_update_downloads():
    new = release("v0.25.0")
    mac = new["assets"].pop(0)
    updated = site["render"](page(), new, repo)
    assert "v0.24.0-macos.zip" in updated
    assert "instalar-linux.sh" not in updated
    assert all(a["browser_download_url"] in updated for a in new["assets"])
    new["assets"].append(mac)
    complete = site["render"](updated, new, repo)
    assert mac["browser_download_url"] in complete
    assert complete.endswith("Histórico v0.24.0")
    assert site["render"](complete, new, repo) == complete


@pytest.mark.parametrize("change", [dict(assets=release("v1.0.0")["assets"][:2]),
                                    dict(draft=True), dict(prerelease=True)])
def test_reject_incomplete_or_unpublished(change):
    with pytest.raises(ValueError):
        site["render"](page(), {**release("v1.0.0"), **change}, repo)
