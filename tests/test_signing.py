#!/usr/bin/env python3
"""Mandatory-signing tests (scripts/validate_package.py).

Signing is mandatory: every version carries public_key +
signature, verified cryptographically, from a publisher
registered in publishers/ with a self-signed identity record
whose key matches. The ML-DSA-65 leg is additive: a present
mldsa_signature must be well-formed and must verify against
the registered mldsa_public_key, failing loud when no ML-DSA
implementation is available.

Keys are throwaway Ed25519 seeds generated per run and used
through the openssl CLI (the same external implementation the
validator falls back to); nothing here touches a real key.
"""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "scripts")
)
import gen_sparse_index as g
import validate_package as v

OPENSSL = shutil.which("openssl")


class Key:
    """Throwaway Ed25519 key via openssl (seed -> PKCS#8 DER)."""

    def __init__(self):
        self._tmp = tempfile.mkdtemp(prefix="spore-test-key-")
        der = bytes.fromhex("302e020100300506032b657004220420") \
            + os.urandom(32)
        self._path = os.path.join(self._tmp, "key.der")
        fd = os.open(self._path, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                     0o600)
        os.write(fd, der)
        os.close(fd)
        out = subprocess.run(
            [OPENSSL, "pkey", "-inform", "DER", "-in", self._path,
             "-pubout", "-outform", "DER"],
            capture_output=True, check=True).stdout
        self.public_key = "ed25519:" + out[-32:].hex()

    def sign(self, payload):
        msg = os.path.join(self._tmp, "msg.bin")
        with open(msg, "wb") as fh:
            fh.write(payload)
        sig = subprocess.run(
            [OPENSSL, "pkeyutl", "-sign", "-inkey", self._path,
             "-keyform", "DER", "-rawin", "-in", msg],
            capture_output=True, check=True).stdout
        return "ed25519:" + sig.hex()

    def cleanup(self):
        shutil.rmtree(self._tmp, ignore_errors=True)


def publisher_text(key, mldsa_public_key=""):
    rec = {"id": "acme-lab", "name": "Acme-Lab",
           "identity_url": "https://github.com/Acme-Lab",
           "public_key": key.public_key, "trust_level": "community",
           "mldsa_public_key": mldsa_public_key}
    lines = ["[publisher]",
             'id = "acme-lab"',
             'name = "Acme-Lab"',
             'identity_url = "https://github.com/Acme-Lab"',
             'public_key = "%s"' % key.public_key,
             'trust_level = "community"']
    if mldsa_public_key:
        lines.append('mldsa_public_key = "%s"' % mldsa_public_key)
    lines.append('identity_signature = "%s"'
                 % key.sign(v.publisher_payload(rec)))
    return "\n".join(lines) + "\n", rec


def entry_text(key, sign=True, mldsa_signature="", publisher="Acme-Lab",
               trust="community"):
    repo = "https://github.com/Acme-Lab/widget"
    commit, sha = "a" * 40, "b" * 64
    lines = ["[package]",
             'name = "widget"',
             'description = "Widget"',
             'repository = "%s"' % repo,
             'publisher = "%s"' % publisher,
             'license = "MIT"',
             'trust_level = "%s"' % trust,
             "",
             "[[versions]]",
             'version = "0.1.0"',
             'tag = "v0.1.0"',
             'commit = "%s"' % commit,
             'sha256 = "%s"' % sha,
             'xphage_min = "0.1.0"',
             "yanked = false"]
    if sign:
        payload = v.entry_payload("widget", "0.1.0", repo, commit, sha)
        lines.append('public_key = "%s"' % key.public_key)
        lines.append('signature = "%s"' % key.sign(payload))
    if mldsa_signature:
        lines.append('mldsa_signature = "%s"' % mldsa_signature)
    return "\n".join(lines) + "\n"


@unittest.skipUnless(OPENSSL, "openssl CLI required")
class MandatorySigningTest(unittest.TestCase):
    def setUp(self):
        self.key = Key()
        self.other = Key()
        self.addCleanup(self.key.cleanup)
        self.addCleanup(self.other.cleanup)
        text, _rec = publisher_text(self.key)
        rec, errs = v.check_publisher("acme-lab.toml", text)
        self.assertEqual(errs, [])
        self.publishers = {"acme-lab": rec}

    def test_registered_signed_entry_passes(self):
        errs = v.check_entry("widget.toml", entry_text(self.key),
                             self.publishers)
        self.assertEqual(errs, [])

    def test_unsigned_version_fails(self):
        errs = v.check_entry("widget.toml",
                             entry_text(self.key, sign=False),
                             self.publishers)
        self.assertTrue(any("mandatory" in e for e in errs), errs)

    def test_half_signed_version_fails(self):
        text = entry_text(self.key)
        text = "\n".join(ln for ln in text.splitlines()
                         if not ln.startswith("signature")) + "\n"
        errs = v.check_entry("widget.toml", text, self.publishers)
        self.assertTrue(any("mandatory" in e for e in errs), errs)

    def test_unregistered_publisher_fails(self):
        errs = v.check_entry("widget.toml", entry_text(self.key), {})
        self.assertTrue(any("not registered" in e for e in errs), errs)

    def test_key_mismatch_with_registered_key_fails(self):
        # Validly signed, but by a key that is not the registered one.
        errs = v.check_entry("widget.toml", entry_text(self.other),
                             self.publishers)
        self.assertTrue(any("does not match the registered key" in e
                            for e in errs), errs)

    def test_tampered_signature_fails(self):
        text = entry_text(self.key).replace('"b' + "b" * 63 + '"',
                                            '"c' + "b" * 63 + '"')
        errs = v.check_entry("widget.toml", text, self.publishers)
        self.assertTrue(any("verification failed" in e for e in errs),
                        errs)

    def test_trust_above_publisher_record_fails(self):
        errs = v.check_entry("widget.toml",
                             entry_text(self.key, trust="official"),
                             self.publishers)
        self.assertTrue(any("exceeds publisher" in e for e in errs),
                        errs)

    def test_identity_signature_must_self_sign(self):
        text, _ = publisher_text(self.key)
        # Re-sign the identity with the wrong key.
        rec = {"id": "acme-lab", "name": "Acme-Lab",
               "identity_url": "https://github.com/Acme-Lab",
               "public_key": self.key.public_key,
               "trust_level": "community", "mldsa_public_key": ""}
        bad = text.rsplit('identity_signature = "', 1)[0] \
            + 'identity_signature = "%s"\n' \
            % self.other.sign(v.publisher_payload(rec))
        rec2, errs = v.check_publisher("acme-lab.toml", bad)
        self.assertIsNone(rec2)
        self.assertTrue(any("identity_signature" in e for e in errs),
                        errs)

    def test_mldsa_malformed_fails(self):
        for bad in ("mldsa65:abcd",
                    "mldsa65:" + "A" * 6618,
                    "ed25519:" + "a" * 6618,
                    "mldsa65:" + "a" * 6617):
            errs = v.check_entry(
                "widget.toml",
                entry_text(self.key, mldsa_signature=bad),
                self.publishers)
            self.assertTrue(any("mldsa_signature must be" in e
                                for e in errs), (bad[:20], errs))

    def test_mldsa_without_registered_key_fails(self):
        errs = v.check_entry(
            "widget.toml",
            entry_text(self.key,
                       mldsa_signature="mldsa65:" + "a" * 6618),
            self.publishers)
        self.assertTrue(any("no registered mldsa_public_key" in e
                            for e in errs), errs)

    def test_mldsa_malformed_registered_key_fails(self):
        text, _ = publisher_text(self.key,
                                 mldsa_public_key="mldsa65:abcd")
        rec, errs = v.check_publisher("acme-lab.toml", text)
        self.assertIsNone(rec)
        self.assertTrue(any("mldsa_public_key must be" in e
                            for e in errs), errs)

    def _publishers_with_mldsa(self):
        text, _ = publisher_text(
            self.key, mldsa_public_key="mldsa65:" + "a" * 3904)
        rec, errs = v.check_publisher("acme-lab.toml", text)
        self.assertEqual(errs, [])
        return {"acme-lab": rec}

    def test_mldsa_unverifiable_fails_loud(self):
        # No ML-DSA implementation available -> error, never a pass.
        with mock.patch.object(v, "mldsa_verify", return_value=None):
            errs = v.check_entry(
                "widget.toml",
                entry_text(self.key,
                           mldsa_signature="mldsa65:" + "b" * 6618),
                self._publishers_with_mldsa())
        self.assertTrue(any("cannot verify ML-DSA" in e for e in errs),
                        errs)

    def test_mldsa_verification_verdict_enforced(self):
        entry = entry_text(self.key,
                           mldsa_signature="mldsa65:" + "b" * 6618)
        pubs = self._publishers_with_mldsa()
        with mock.patch.object(v, "mldsa_verify", return_value=True):
            self.assertEqual(
                v.check_entry("widget.toml", entry, pubs), [])
        with mock.patch.object(v, "mldsa_verify", return_value=False):
            errs = v.check_entry("widget.toml", entry, pubs)
        self.assertTrue(any("ML-DSA signature verification failed" in e
                            for e in errs), errs)

    def test_index_dir_end_to_end(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "packages"))
            os.makedirs(os.path.join(root, "publishers"))
            text, _ = publisher_text(self.key)
            with open(os.path.join(root, "publishers",
                                   "acme-lab.toml"), "w") as fh:
                fh.write(text)
            with open(os.path.join(root, "packages",
                                   "widget.toml"), "w") as fh:
                fh.write(entry_text(self.key))
            with contextlib.redirect_stdout(io.StringIO()):
                checked, nerrors = v.validate_packages_dir(
                    os.path.join(root, "packages"), "packages")
            self.assertEqual((checked, nerrors), (1, 0))
            # Removing the registry must fail the whole index.
            os.remove(os.path.join(root, "publishers", "acme-lab.toml"))
            os.rmdir(os.path.join(root, "publishers"))
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                _checked, nerrors = v.validate_packages_dir(
                    os.path.join(root, "packages"), "packages")
            self.assertGreater(nerrors, 0)

    def test_sparse_mirrors_publisher_record(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "packages"))
            os.makedirs(os.path.join(root, "publishers"))
            text, _ = publisher_text(self.key)
            with open(os.path.join(root, "publishers",
                                   "acme-lab.toml"), "w") as fh:
                fh.write(text)
            expected = g.expected_files(root)
            rel = os.path.join("sparse", "publishers", "acme-lab.toml")
            self.assertEqual(expected[rel].decode(), text)
            self.assertIn(b"sparse/publishers/{id}.toml",
                          expected[os.path.join("sparse",
                                                "config.json")])


if __name__ == "__main__":
    unittest.main()
