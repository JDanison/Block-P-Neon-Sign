"""Makes signed files for the tests of updater.py and send_change.py."""
import hashlib, io, json, subprocess, tarfile, time

import pytest

import updater as U

SIGN = "7k2m-9qxp"


def make_key(d, name):
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(d / name)], check=True, capture_output=True)
    return d / name


def signers(main, spare):
    return "".join(f'{w} namespaces="{U.NAMESPACE}" {" ".join(k.with_suffix(".pub").read_text().split()[:2])}\n'
                   for w, k in ((U.MAIN, main), (U.SPARE, spare)))


def signature(key, raw, tmp, namespace=U.NAMESPACE):
    f = tmp / f"d{time.monotonic_ns()}"
    f.write_bytes(raw)
    subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", namespace, str(f)], check=True, capture_output=True)
    return f.with_name(f.name + ".sig").read_bytes()


def tar(files, special=()):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as t:
        for name, data in files.items():
            m = tarfile.TarInfo(name)
            m.size = len(data)
            t.addfile(m, io.BytesIO(data))
        for m in special:
            t.addfile(m)
    return buf.getvalue()


SMALL = {n: b"" for n in U.MUST_HAVE}


class Maker:
    def __init__(self, tmp, keys):
        self.tmp, self.keys = tmp, keys
        self.places = U.Places(tmp / "root", tmp / "home")
        self.places.app.mkdir(parents=True)
        self.places.inbox.mkdir()
        U.write(self.places.keys, signers(keys["main"], keys["spare"]).encode())
        U.write(self.places.sign_id, (SIGN + "\n").encode())

    def make(self, app=None, key="main", namespace=U.NAMESPACE, raw=None, **d):
        app = tar(SMALL) if app is None else app
        d = {"format": 1, "sign": SIGN, "number": 100, "title": "Gold", "text": "Turns gold.", "features": [],
             "size": len(app), "sha256": hashlib.sha256(app).hexdigest(), **d}
        raw = raw if raw is not None else json.dumps(d).encode()
        return U.pack(raw, signature(self.keys[key], raw, self.tmp, namespace), app)

    def read(self, data):
        p = self.tmp / "file"
        p.write_bytes(data)
        return U.read_change(p, self.places)

    def refused(self, data, words=None):
        with pytest.raises(U.Refused, match=words):
            self.read(data)
        return True
