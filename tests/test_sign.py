import base64
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from catalog import build
from catalog.sign import SigningError, keygen, load_trusted, public_b64, sign, verify, verify_bytes


class SignTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.key = root / "config" / "signing.key"
        self.trusted = root / "keys" / "trusted.txt"
        self.site = root / "site" / "v1"
        self.site.mkdir(parents=True)
        (self.site / "manifest.json").write_text(json.dumps({"contentVersion": "aaaaaaaa"}, indent=2) + "\n")

    def tearDown(self):
        self._tmp.cleanup()

    def test_keygen_writes_a_private_key_and_trusts_its_public_half(self):
        public = keygen(self.key, self.trusted)
        self.assertEqual(stat.S_IMODE(os.stat(self.key).st_mode), 0o600)
        self.assertEqual([public_b64(k) for k in load_trusted(self.trusted)], [public])
        self.assertEqual(len(base64.b64decode(public)), 32)

    def test_keygen_never_overwrites_a_key(self):
        keygen(self.key, self.trusted)
        before = self.key.read_bytes()
        with self.assertRaises(SigningError):
            keygen(self.key, self.trusted)
        self.assertEqual(self.key.read_bytes(), before)

    def test_sign_then_verify(self):
        keygen(self.key, self.trusted)
        sign(self.site, self.key, self.trusted)
        signature = (self.site / "manifest.json.sig").read_text()
        self.assertTrue(signature.endswith("\n"))
        self.assertEqual(len(base64.b64decode(signature.strip())), 64)
        verify(self.site, self.trusted)

    def test_a_changed_manifest_no_longer_verifies(self):
        keygen(self.key, self.trusted)
        sign(self.site, self.key, self.trusted)
        (self.site / "manifest.json").write_text('{"contentVersion": "bbbbbbbb"}\n')
        with self.assertRaises(SigningError):
            verify(self.site, self.trusted)

    def test_unsigned_site_does_not_verify(self):
        keygen(self.key, self.trusted)
        with self.assertRaisesRegex(SigningError, "not released"):
            verify(self.site, self.trusted)

    def test_signing_with_an_untrusted_key_is_refused(self):
        keygen(self.key, self.trusted)
        self.trusted.write_text(public_b64(Ed25519PrivateKey.generate().public_key()) + "\n")
        with self.assertRaisesRegex(SigningError, "not in keys/trusted.txt"):
            sign(self.site, self.key, self.trusted)
        self.assertFalse((self.site / "manifest.json.sig").exists())

    def test_any_trusted_key_verifies(self):
        other = Ed25519PrivateKey.generate()
        signature = base64.b64encode(other.sign(b"manifest")).decode() + "\n"
        trusted = [Ed25519PrivateKey.generate().public_key(), other.public_key()]
        verify_bytes(b"manifest", signature, trusted)
        with self.assertRaises(SigningError):
            verify_bytes(b"manifest", signature, trusted[:1])

    def test_malformed_signatures_are_rejected(self):
        trusted = [Ed25519PrivateKey.generate().public_key()]
        for bad in ["", "not base64!", base64.b64encode(b"short").decode()]:
            with self.assertRaises(SigningError, msg=bad):
                verify_bytes(b"manifest", bad, trusted)
        with self.assertRaisesRegex(SigningError, "lists no keys"):
            verify_bytes(b"manifest", "x", [])

    def test_trusted_file_allows_comments_and_rejects_garbage(self):
        public = public_b64(Ed25519PrivateKey.generate().public_key())
        self.trusted.parent.mkdir(parents=True)
        self.trusted.write_text(f"# the owner's key\n\n{public}  # added 2026-12-13\n")
        self.assertEqual(len(load_trusted(self.trusted)), 1)
        self.trusted.write_text("not-a-key\n")
        with self.assertRaises(SigningError):
            load_trusted(self.trusted)


class BuildOutGuardTests(unittest.TestCase):
    def test_out_may_not_overlap_site(self):
        site = build.REPO / "site"
        for out in (site, site / "v1", build.REPO):
            with self.assertRaises(SystemExit, msg=str(out)):
                build.main(["--out", str(out)])


if __name__ == "__main__":
    unittest.main()
