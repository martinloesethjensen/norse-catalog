"""Signs and verifies site/v1/manifest.json with Ed25519 (see docs/signing.md).

    python3 -m catalog.sign keygen   # once: make the key pair, trust its public key
    python3 -m catalog.sign sign     # write site/v1/manifest.json.sig (owner only)
    python3 -m catalog.sign verify   # check the signature against keys/trusted.txt
    python3 -m catalog.sign pubkey   # print your key's public half

The private key lives on the owner's machine only: $NORSE_CATALOG_SIGNING_KEY, or
~/.config/norse-catalog/signing.key (PKCS#8 PEM, mode 0600). It never reaches GitHub.

manifest.json.sig is the base64 of the 64-byte signature over the manifest's exact bytes,
plus a newline: the format the apps verify (CatalogSigningKeys in norse-mixology).

keys/trusted.txt lists the public keys this repo accepts, one base64 raw 32-byte key per
line (# comments allowed). It is a guard against signing with the wrong key or publishing
an unsigned manifest; the trust that matters is the list compiled into the apps.
"""
from __future__ import annotations

import argparse
import base64
import os
import sys
from datetime import date
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

REPO = Path(__file__).resolve().parent.parent
SITE_V1 = REPO / "site" / "v1"
TRUSTED = REPO / "keys" / "trusted.txt"
DEFAULT_KEY = Path.home() / ".config" / "norse-catalog" / "signing.key"


class SigningError(Exception):
    pass


def key_path() -> Path:
    return Path(os.environ.get("NORSE_CATALOG_SIGNING_KEY") or DEFAULT_KEY)


def public_b64(key: Ed25519PublicKey) -> str:
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def load_trusted(path: Path = TRUSTED) -> list[Ed25519PublicKey]:
    if not path.exists():
        return []
    keys = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        try:
            raw = base64.b64decode(line, validate=True)
            keys.append(Ed25519PublicKey.from_public_bytes(raw))
        except ValueError as exc:
            raise SigningError(f"{path.name} line {number} is not a base64 raw Ed25519 public key") from exc
    return keys


def load_private(path: Path) -> Ed25519PrivateKey:
    if not path.exists():
        raise SigningError(f"no signing key at {path}; run 'make keygen' once (see docs/signing.md)")
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise SigningError(f"{path} is not an Ed25519 key")
    return key


def signature_text(key: Ed25519PrivateKey, manifest: bytes) -> str:
    return base64.b64encode(key.sign(manifest)).decode() + "\n"


def verify_bytes(manifest: bytes, signature: str, trusted: list[Ed25519PublicKey]) -> None:
    """Raises SigningError unless `signature` (the .sig file's text) is by a trusted key."""
    if not trusted:
        raise SigningError("keys/trusted.txt lists no keys")
    try:
        raw = base64.b64decode(signature.strip(), validate=True)
    except ValueError as exc:
        raise SigningError("manifest.json.sig is not base64") from exc
    if len(raw) != 64:
        raise SigningError("manifest.json.sig is not a 64-byte Ed25519 signature")
    for key in trusted:
        try:
            key.verify(raw, manifest)
            return
        except InvalidSignature:
            continue
    raise SigningError("manifest.json.sig does not verify against any key in keys/trusted.txt")


def keygen(path: Path, trusted_path: Path = TRUSTED) -> str:
    if path.exists():
        raise SigningError(f"{path} already exists; refusing to overwrite a signing key")
    key = Ed25519PrivateKey.generate()
    path.parent.mkdir(parents=True, exist_ok=True)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(pem)
    public = public_b64(key.public_key())
    trusted_path.parent.mkdir(parents=True, exist_ok=True)
    with trusted_path.open("a", encoding="utf-8") as handle:
        handle.write(f"{public}  # added {date.today().isoformat()}\n")
    return public


def sign(site_v1: Path, path: Path, trusted_path: Path = TRUSTED) -> None:
    key = load_private(path)
    public = public_b64(key.public_key())
    if public not in {public_b64(k) for k in load_trusted(trusted_path)}:
        raise SigningError(f"your key ({public}) is not in keys/trusted.txt; add it in a pull request first")
    manifest = (site_v1 / "manifest.json").read_bytes()
    (site_v1 / "manifest.json.sig").write_text(signature_text(key, manifest), encoding="utf-8")


def verify(site_v1: Path, trusted_path: Path = TRUSTED) -> None:
    sig = site_v1 / "manifest.json.sig"
    if not sig.exists():
        raise SigningError("site/v1/manifest.json.sig is missing: the catalog is not released (make release)")
    verify_bytes((site_v1 / "manifest.json").read_bytes(), sig.read_text(encoding="utf-8"), load_trusted(trusted_path))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m catalog.sign", description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["keygen", "sign", "verify", "pubkey"])
    parser.add_argument("--site", type=Path, default=SITE_V1, help="the v1 folder (default site/v1)")
    args = parser.parse_args(argv)
    try:
        if args.command == "keygen":
            public = keygen(key_path())
            print(f"Private key: {key_path()} (back it up offline; never commit it)")
            print(f"Public key added to keys/trusted.txt: {public}")
            print("In norse-mixology, set CatalogConfig.signingKeys (ios/NorseMixology/Catalog/CatalogLaunch.swift) to:")
            print(f'    static let signingKeys: [String] = ["{public}"]')
        elif args.command == "pubkey":
            print(public_b64(load_private(key_path()).public_key()))
        elif args.command == "sign":
            sign(args.site, key_path())
            print(f"Signed {args.site / 'manifest.json'}")
        else:
            verify(args.site)
            print("manifest.json.sig verifies against keys/trusted.txt")
    except SigningError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
