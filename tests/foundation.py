"""An image must supply its own host key. Never trust a listener on a forwarded port."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "infra"))
import foundation as f


def reject(fn, *args):
    try:
        fn(*args)
    except (ValueError, OSError):
        return
    raise AssertionError("Incorrect host identity accepted")


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    folder = root / "ssh"
    image = root / "image"
    pin = folder / "known_hosts"
    reject(f.client_keys, folder, False)
    assert not folder.exists()
    first = f.client_keys(folder, True)
    second = f.client_keys(root / "other", True)
    public = first.read_bytes()
    secret = folder / "guest"
    before = secret.stat().st_mtime_ns
    assert first == f.client_keys(folder, True) and before == secret.stat().st_mtime_ns
    secret.chmod(0o644)
    reject(f.client_keys, folder, True)
    secret.chmod(0o600)
    first.write_bytes(second.read_bytes())
    reject(f.client_keys, folder, True)
    first.unlink()
    reject(f.client_keys, folder, True)
    assert not first.exists() and before == secret.stat().st_mtime_ns
    first.write_bytes(public)
    f.client_keys(folder, False)
    key = image / f.HOST_KEY
    key.parent.mkdir(parents=True)
    key.write_bytes(second.read_bytes())
    reject(f.pin_local, image, folder, False)
    assert not pin.exists()
    f.pin_local(image, folder, True)
    original = pin.read_bytes()
    assert original.decode().split() == [f.ALIAS, *second.read_text().split()[:2]]
    f.pin_local(image, folder, False)
    key.write_bytes(public)
    reject(f.pin_local, image, folder, True)
    assert original == pin.read_bytes()
    pin.unlink()
    pin.symlink_to(second)
    reject(f.pin_local, image, folder, True)
    assert pin.is_symlink()

print("Local identity, private modes, partial key pairs, changed images and existing pins checked.")
