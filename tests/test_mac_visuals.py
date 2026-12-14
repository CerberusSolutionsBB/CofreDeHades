import os
import sys

import pytest

from hades import mac_visuals


def test_icons_fall_back_outside_macos(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    mac_visuals._image.cache_clear()
    assert mac_visuals.symbol("sidebar.left", "#ffffff", 16) is None
    assert mac_visuals.file_icon("pdf", 80) is None
    assert not mac_visuals.dark_appearance()
    mac_visuals._image.cache_clear()


@pytest.mark.skipif(sys.platform != "darwin" or not os.environ.get("HADES_TEST_APPKIT"),
                    reason="Execute com HADES_TEST_APPKIT=1 em uma sessão gráfica do Mac")
@pytest.mark.parametrize("kind,name", [("folder", ""), ("file", "pdf"), ("file", "")])
def test_system_icon(kind, name):
    image = mac_visuals._image(kind, name, 80)
    assert image.mode == "RGBA"
    assert max(image.size) == 80
    assert image.getbbox()
