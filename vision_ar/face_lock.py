import hashlib
import hmac
import os
from pathlib import Path

file = (
    Path(os.environ["ATLAS_WORKSPACE"]) / "pin.key"
    if os.getenv("ATLAS_TEST")
    else Path("config/pin.key")
)


def save(pin):
    if not pin.isdecimal() or len(pin) < 6:
        raise ValueError("Минимум шесть цифр")
    salt = os.urandom(16)
    with file.open("xb") as f:
        f.write(salt + hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, 600000))


def verify(pin):
    raw = file.read_bytes()
    return hmac.compare_digest(
        raw[16:], hashlib.pbkdf2_hmac("sha256", pin.encode(), raw[:16], 600000)
    )


if __name__ == "__main__":
    import getpass

    save(getpass.getpass("PIN: "))
