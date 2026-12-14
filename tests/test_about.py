"""Página Sobre: histórico de versões e informações do sistema."""
import re

from hades import __version__, changelog
from hades.about_ui import TABS, system_info


def test_changelog_starts_with_installed_version():
    numbers = [number for number, *_ in changelog.VERSIONS]
    assert numbers[0] == __version__
    assert len(numbers) == len(set(numbers))
    for number, date, title, items in changelog.VERSIONS:
        assert re.fullmatch(r"\d+\.\d+\.\d+", number)
        assert re.fullmatch(r"\d\d/\d\d/\d{4}", date)
        assert title and items
    assert changelog.changes_for(__version__)
    assert changelog.changes_for("0.0.0") == []


def test_about_has_author_and_all_sections():
    assert changelog.AUTHOR and changelog.REPOSITORY_URL.startswith("https://github.com/")
    keys = {key for key, _ in TABS}
    assert {"geral", "novidades", "privacidade", "creditos", "sistema", "atalhos"} <= keys


def test_system_info_without_engine():
    rows = dict(system_info())
    assert __version__ in rows["Aplicativo"]
    assert rows["Python"]
