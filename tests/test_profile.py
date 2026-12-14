import os

import pytest
from PIL import Image

from hades import config, crypto
from hades.profile import Profile, avatar, load_profile, prepare_photo, profile_path, save_profile


def test_private_profile_per_account(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    key = os.urandom(32)
    profile = Profile("Nome pessoal", b"foto")
    save_profile(42, key, profile)
    assert b"Nome pessoal" not in profile_path(42).read_bytes()
    assert load_profile(42, key, "Nome inicial") == profile
    assert load_profile(43, key, "Outra conta") == Profile("Outra conta")
    with pytest.raises(crypto.IntegrityError):
        load_profile(42, os.urandom(32), "Nome inicial")
    save_profile(42, key, Profile("Novo nome"))
    assert not load_profile(42, key, "").photo


def test_avatar_crop_and_default(tmp_path):
    path = tmp_path / "portrait.jpg"
    Image.new("RGB", (500, 800), "red").save(path)
    photo = prepare_photo(path)
    for data in (photo, b""):
        icon = avatar(data, 36)
        assert icon.size == (36, 36)
        assert icon.getpixel((0, 0))[3] == 0
        assert icon.getpixel((18, 18))[3] == 255
