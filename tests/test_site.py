import runpy
from pathlib import Path

import pytest

site = runpy.run_path(str(Path(__file__).parents[1] / "packaging" / "update_site.py"))
repo = "owner/project"


def release(tag):
    assets = []
    for suffix in site["SUFFIXES"]:
        name = f"cofre-de-hades-{tag}-{suffix}"
        url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
        assets.append(dict(name=name, browser_download_url=url, state="uploaded", size=100))
    return dict(tag_name=tag, assets=assets, draft=False, prerelease=False)


def page(tag):
    links = "".join(f'<a href="{a["browser_download_url"]}"></a>' for a in release(tag)["assets"])
    return f'<section id="baixar">Versão <strong>{tag}</strong>{links}</section>Histórico v0.24.0'


def test_update_downloads():
    new = release("v0.25.1")
    updated = site["render"](page("v0.24.0"), new, repo)
    assert updated == page("v0.25.1")
    assert site["render"](updated, new, repo) == updated


@pytest.mark.parametrize("change", [dict(assets=release("v1.0.0")["assets"][:1]),
                                    dict(draft=True), dict(prerelease=True)])
def test_reject_incomplete_or_unpublished(change):
    with pytest.raises(ValueError):
        site["render"](page("v0.24.0"), {**release("v1.0.0"), **change}, repo)
