"""Perfil local do Cofre, separado por conta e protegido pela chave do cofre."""
import base64
import json
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageDraw, ImageOps

from . import config, crypto


@dataclass
class Profile:
    name: str
    photo: bytes = b""


def profile_path(account_id):
    return config.data_dir() / f"profile-{account_id}.enc"


def save_profile(account_id, key, profile):
    raw = json.dumps({"name": profile.name,
                      "photo": base64.b64encode(profile.photo).decode("ascii")}).encode()
    aad = f"hades:profile:v1:{account_id}".encode()
    config.write_private(profile_path(account_id), crypto.encrypt_bytes(key, raw, aad))


def load_profile(account_id, key, default_name):
    path = profile_path(account_id)
    if not path.exists():
        return Profile(default_name)
    aad = f"hades:profile:v1:{account_id}".encode()
    data = json.loads(crypto.decrypt_bytes(key, path.read_bytes(), aad))
    return Profile(data["name"], base64.b64decode(data["photo"], validate=True))


def prepare_photo(path):
    with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as source:
        if source.width * source.height > 40_000_000:
            raise ValueError("Imagem muito grande")
        image = ImageOps.fit(ImageOps.exif_transpose(source).convert("RGB"), (256, 256),
                             method=Image.Resampling.LANCZOS)
    output = BytesIO()
    image.info.clear()
    image.save(output, "PNG")
    return output.getvalue()


def avatar(photo, size):
    if photo:
        with Image.open(BytesIO(photo)) as source:
            image = source.convert("RGB")
    else:
        image = Image.new("RGB", (256, 256), "#1859a4")
        draw = ImageDraw.Draw(image)
        draw.ellipse((83, 43, 173, 133), fill="white")
        draw.ellipse((39, 150, 217, 308), fill="white")
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).ellipse((0, 0, image.width-1, image.height-1), fill=255)
    image.putalpha(mask)
    return image.resize((size, size), Image.Resampling.LANCZOS)
