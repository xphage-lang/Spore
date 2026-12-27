#!/usr/bin/env python3
"""Validate Spore registry entries (packages/*.toml) and the
publisher registry (publishers/*.toml).

Signing is mandatory: every version of every package must
carry public_key + signature, cryptographically verified, and
the publisher must be registered in publishers/ with that
exact key (self-signed identity record). An optional ML-DSA-65
leg (mldsa_signature per version, mldsa_public_key in the
publisher record) is additive: when present it must verify,
and verification fails loud when no ML-DSA implementation is
available.

This is the CI-friendly mirror of the canonical XPhage
validator (tools/validate.xp in this repository, run locally
as `./spore validate`). It implements exactly the same rule
set -- the strict registry-entry TOML subset and the section
12 schema checks -- so a submission gets the same verdict in
a GitHub Actions job that has no XPhage toolchain as it does
from the XPhage tool. The two implementations are exercised
against the same fixtures by tests/run_e2e.sh.

Why a mirror at all: the specification's publishing flow
(section 5) gates merges on CI validation, and its example
workflow runs a Python script. Building the XPhage compiler
in every registry PR is possible (the validate workflow in
.github/workflows/validate.yml does it in a second job, as
the canonical cross-check), but a zero-dependency Python gate
keeps the common path fast and runner-agnostic.

Usage:
    validate_package.py [PATH ...]

Each PATH may be an index root (containing packages/), a
packages/ directory itself, or a single entry file. With no
arguments, the current directory is treated as an index root.

Exit codes: 0 = all entries valid, 1 = validation errors,
2 = an index/packages directory could not be found or read.
"""

import json
import os
import unicodedata
import shutil
import subprocess
import sys
import tempfile

# ------------------------------------------------------------------
# Strict TOML subset parser (mirrors tools/spore_toml.xh)
# ------------------------------------------------------------------


class VErr(Exception):
    def __init__(self, msg, pos):
        super().__init__(msg)
        self.msg = msg
        self.pos = pos


def strip_comment(line):
    in_basic = in_lit = esc = False
    for i, ch in enumerate(line):
        if esc:
            esc = False
        elif in_basic and ch == "\\":
            esc = True
        elif in_lit:
            if ch == "'":
                in_lit = False
        elif in_basic:
            if ch == '"':
                in_basic = False
        elif ch == '"':
            in_basic = True
        elif ch == "'":
            in_lit = True
        elif ch == "#":
            return line[:i]
    return line


def bracket_depth(s):
    in_basic = in_lit = esc = False
    depth = 0
    for ch in s:
        if esc:
            esc = False
        elif in_basic and ch == "\\":
            esc = True
        elif in_lit:
            if ch == "'":
                in_lit = False
        elif in_basic:
            if ch == '"':
                in_basic = False
        elif ch == '"':
            in_basic = True
        elif ch == "'":
            in_lit = True
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
    return depth


def is_ws(ch):
    return ch in " \t\n\r"


def skip_ws(s, p):
    while p < len(s) and is_ws(s[p]):
        p += 1
    return p


def hexval(ch):
    if "0" <= ch <= "9":
        return ord(ch) - 48
    if "a" <= ch <= "f":
        return ord(ch) - 87
    if "A" <= ch <= "F":
        return ord(ch) - 55
    return -1


def scan_basic(s, pos):
    if s[pos:pos + 3] == '"""':
        raise VErr("multi-line strings are not part of the registry entry format", pos)
    out = []
    i = pos + 1
    while i < len(s):
        ch = s[i]
        if ch == '"':
            return ("str", "".join(out)), i + 1
        if ch == "\n":
            raise VErr("newline in string (multi-line strings are not part of the registry entry format)", i)
        if ch == "\\":
            if i + 1 >= len(s):
                raise VErr("unterminated string", pos)
            e = s[i + 1]
            simple = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f",
                      '"': '"', "\\": "\\"}
            if e in simple:
                out.append(simple[e])
                i += 2
            elif e in ("u", "U"):
                ndig = 4 if e == "u" else 8
                if i + 2 + ndig > len(s):
                    raise VErr("truncated unicode escape", i)
                cp = 0
                for j in range(ndig):
                    hv = hexval(s[i + 2 + j])
                    if hv < 0:
                        raise VErr("invalid hex digit in unicode escape", i)
                    cp = cp * 16 + hv
                if cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:
                    raise VErr("unicode escape is not a valid scalar value", i)
                out.append(chr(cp))
                i += 2 + ndig
            else:
                raise VErr("invalid escape sequence '\\%s'" % e, i)
        else:
            out.append(ch)
            i += 1
    raise VErr("unterminated string", pos)


def scan_literal(s, pos):
    i = pos + 1
    while i < len(s):
        ch = s[i]
        if ch == "'":
            return ("str", s[pos + 1:i]), i + 1
        if ch == "\n":
            raise VErr("newline in string (multi-line strings are not part of the registry entry format)", i)
        i += 1
    raise VErr("unterminated string", pos)


def is_bare_key_char(ch):
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9") or ch in "-_"


def parse_key(s, pos):
    p = skip_ws(s, pos)
    if p >= len(s):
        raise VErr("expected a key", p)
    ch = s[p]
    if ch == '"':
        v, np = scan_basic(s, p)
        return v[1], np
    if ch == "'":
        v, np = scan_literal(s, p)
        return v[1], np
    out = []
    i = p
    while i < len(s) and is_bare_key_char(s[i]):
        out.append(s[i])
        i += 1
    if not out:
        raise VErr("expected a key", p)
    return "".join(out), i


def delim_at(s, p):
    if p >= len(s):
        return True
    return is_ws(s[p]) or s[p] in ",]}"


def parse_number(s, pos):
    i = pos
    while i < len(s) and not delim_at(s, i):
        i += 1
    tok = s[pos:i]
    if not tok:
        raise VErr("invalid value", pos)
    if tok in ("inf", "+inf", "-inf", "nan", "+nan", "-nan"):
        return ("float", tok), i
    if "T" in tok or ":" in tok:
        raise VErr("date/time value '%s' is not part of the registry entry format" % tok, pos)
    body = tok[1:] if tok[:1] in ("+", "-") else tok
    if body.startswith(("0x", "0o", "0b")):
        raise VErr("non-decimal integer '%s' is not part of the registry entry format" % tok, pos)
    if "." in body or "e" in body or "E" in body:
        digits = 0
        ok = bool(body)
        for c in body:
            if "0" <= c <= "9":
                digits += 1
            elif c not in ".eE+-_":
                ok = False
        if ok and digits > 0:
            return ("float", tok), i
        raise VErr("invalid number '%s'" % tok, pos)
    if not body:
        raise VErr("invalid value '%s'" % tok, pos)
    ok = True
    for k, c in enumerate(body):
        if "0" <= c <= "9":
            pass
        elif c == "_":
            if k == 0 or k == len(body) - 1:
                ok = False
            elif not ("0" <= body[k - 1] <= "9" and "0" <= body[k + 1] <= "9"):
                ok = False
        else:
            ok = False
    if not ok:
        raise VErr("invalid value '%s'" % tok, pos)
    return ("int", tok.replace("_", "")), i


def parse_value(s, pos):
    p = skip_ws(s, pos)
    if p >= len(s):
        raise VErr("missing value", p)
    ch = s[p]
    if ch == '"':
        return scan_basic(s, p)
    if ch == "'":
        return scan_literal(s, p)
    if ch == "[":
        return parse_array(s, p)
    if ch == "{":
        return parse_table(s, p)
    if ch in "tf":
        if s[p:p + 4] == "true" and delim_at(s, p + 4):
            return ("bool", True), p + 4
        if s[p:p + 5] == "false" and delim_at(s, p + 5):
            return ("bool", False), p + 5
        raise VErr("invalid value (expected 'true' or 'false')", p)
    return parse_number(s, p)


def parse_array(s, pos):
    elems = []
    p = pos + 1
    while True:
        p = skip_ws(s, p)
        if p >= len(s):
            raise VErr("unterminated array", pos)
        if s[p] == "]":
            return ("arr", elems), p + 1
        v, p = parse_value(s, p)
        elems.append(v)
        p = skip_ws(s, p)
        if p >= len(s):
            raise VErr("unterminated array", pos)
        if s[p] == ",":
            p += 1
        elif s[p] == "]":
            return ("arr", elems), p + 1
        else:
            raise VErr("expected ',' or ']' in array", p)


def parse_table(s, pos):
    items = []
    keys = set()
    p = skip_ws(s, pos + 1)
    if p < len(s) and s[p] == "}":
        return ("tbl", items), p + 1
    while True:
        kstart = p
        key, p = parse_key(s, p)
        if key in keys:
            raise VErr("duplicate key '%s' in inline table" % key, kstart)
        keys.add(key)
        p = skip_ws(s, p)
        if p >= len(s) or s[p] != "=":
            raise VErr("expected '=' after key in inline table", p)
        v, p = parse_value(s, p + 1)
        items.append((key, v))
        p = skip_ws(s, p)
        if p >= len(s):
            raise VErr("unterminated inline table", pos)
        if s[p] == ",":
            q = skip_ws(s, p + 1)
            if q < len(s) and s[q] == "}":
                raise VErr("trailing comma in inline table", p)
            p += 1
        elif s[p] == "}":
            return ("tbl", items), p + 1
        else:
            raise VErr("expected ',' or '}' in inline table", p)


def header_name(inner0):
    inner = inner0.strip()
    if not inner:
        return None
    segs = []
    for part in inner.split("."):
        seg = part.strip()
        if not seg or not all(is_bare_key_char(c) for c in seg):
            return None
        segs.append(seg)
    return ".".join(segs)


class Inst:
    def __init__(self, sec, is_array, line):
        self.sec = sec
        self.is_array = is_array
        self.line = line
        self.keys = []  # list of (key, value, line)

    def find(self, key):
        for k, v, _ln in self.keys:
            if k == key:
                return v
        return None

    def has(self, key):
        return any(k == key for k, _v, _ln in self.keys)

    def key_line(self, key):
        for k, _v, ln in self.keys:
            if k == key:
                return ln
        return self.line


def parse(text):
    """Returns (instances, errors); errors are 'line N: message'."""
    insts = []
    errors = []
    cur = Inst("", False, 0)
    buf = ""
    buf_line = 0
    lines = text.split("\n")
    for idx, raw0 in enumerate(lines):
        lineno = idx + 1
        raw = strip_comment(raw0)
        if buf == "" and raw.strip() == "":
            continue
        if buf == "":
            buf_line = lineno
            buf = raw
        else:
            buf = buf + "\n" + raw
        d = bracket_depth(buf)
        if d < 0:
            errors.append("line %d: unbalanced closing bracket" % lineno)
            buf = ""
            continue
        if d != 0:
            continue
        tt = buf.strip()
        buf = ""
        if tt.startswith("[["):
            if not tt.endswith("]]") or len(tt) < 5:
                errors.append("line %d: malformed array-table header" % buf_line)
                continue
            nm = header_name(tt[2:-2])
            if nm is None:
                errors.append("line %d: invalid section name in header" % buf_line)
                continue
            insts.append(cur)
            cur = Inst(nm, True, buf_line)
        elif tt.startswith("["):
            if not tt.endswith("]") or len(tt) < 3:
                errors.append("line %d: malformed section header" % buf_line)
                continue
            nm = header_name(tt[1:-1])
            if nm is None:
                errors.append("line %d: invalid section name in header" % buf_line)
                continue
            insts.append(cur)
            cur = Inst(nm, False, buf_line)
        else:
            try:
                key, p = parse_key(tt, 0)
            except VErr as e:
                errors.append("line %d: %s" % (buf_line + tt[:e.pos].count("\n"), e.msg))
                continue
            p = skip_ws(tt, p)
            if p < len(tt) and tt[p] == ".":
                errors.append("line %d: dotted keys are not part of the registry entry format" % buf_line)
                continue
            if p >= len(tt) or tt[p] != "=":
                errors.append("line %d: expected '=' after key '%s'" % (buf_line, key))
                continue
            vtext = tt[p + 1:]
            try:
                val, vp = parse_value(vtext, 0)
            except VErr as e:
                errors.append("line %d: %s" % (buf_line + vtext[:e.pos].count("\n"), e.msg))
                continue
            after = skip_ws(vtext, vp)
            if after < len(vtext):
                errors.append("line %d: trailing characters after value"
                              % (buf_line + vtext[:after].count("\n")))
                continue
            dup_line = None
            for k, _v, ln in cur.keys:
                if k == key:
                    dup_line = ln
            if dup_line is not None:
                errors.append("line %d: duplicate key '%s' (first defined at line %d)"
                              % (buf_line, key, dup_line))
                continue
            cur.keys.append((key, val, buf_line))
    if buf != "":
        errors.append("line %d: unterminated array or inline table" % buf_line)
    insts.append(cur)
    return insts, errors


# ------------------------------------------------------------------
# Schema validation (mirrors tools/spore_index.xh)
# ------------------------------------------------------------------


def is_name_char(ch):
    return ("a" <= ch <= "z") or ("0" <= ch <= "9") or ch in "-_"


def valid_pkg_name(name):
    if not name:
        return False
    if not ("a" <= name[0] <= "z"):
        return False
    return all(is_name_char(c) for c in name)


def valid_publisher_username(name):
    # Publisher identity is a profile or organisation USERNAME
    # only (the git-host account name, e.g. "cybernahid-dev" or
    # "AeonCoreX-Lab"), never a personal or organisation display
    # name. Display names contain spaces and are rejected.
    if not name or len(name) > 64:
        return False
    def alnum(c):
        return ("a" <= c <= "z") or ("A" <= c <= "Z") or ("0" <= c <= "9")
    if not alnum(name[0]) or not alnum(name[-1]):
        return False
    prev_sep = False
    for c in name:
        if alnum(c):
            prev_sep = False
        elif c in "-_.":
            if prev_sep:
                return False
            prev_sep = True
        else:
            return False
    return True


def repo_owner(repo):
    # The owner (profile/organisation username) named by a
    # declared repository URL: first path segment of a
    # host-based URL. "" for file:// and local paths.
    u = repo.strip()
    if not u or u.startswith("/"):
        return ""
    sep = u.find("://")
    if sep > 0:
        if u[:sep] == "file":
            return ""
        rest = u[sep + 3:]
        slash = rest.find("/")
        if slash < 0:
            return ""
        path = rest[slash + 1:]
    else:
        at = u.find("@")
        colon = u.find(":")
        if at > 0 and colon > at:
            path = u[colon + 1:]
        else:
            return ""
    path = path.lstrip("/")
    parts = path.split("/")
    if len(parts) < 2:
        return ""
    return parts[0]


def ver_ident_ok(s):
    if not s:
        return False
    return all(("0" <= c <= "9") or ("a" <= c <= "z") or ("A" <= c <= "Z") or c == "-"
               for c in s)


def ver_normalised(s0):
    s = s0.strip()
    if s.startswith("v"):
        s = s[1:]
    plus = s.find("+")
    if plus >= 0:
        build = s[plus + 1:]
        s = s[:plus]
        if not build:
            return None
        if any(not ver_ident_ok(p) for p in build.split(".")):
            return None
    pre = ""
    dash = s.find("-")
    if dash >= 0:
        pre = s[dash + 1:]
        s = s[:dash]
        if not pre:
            return None
        if any(not ver_ident_ok(p) for p in pre.split(".")):
            return None
    parts = s.split(".")
    if not (1 <= len(parts) <= 3):
        return None
    nums = []
    for comp in parts:
        if not comp or not all("0" <= c <= "9" for c in comp):
            return None
        nums.append(int(comp))
    while len(nums) < 3:
        nums.append(0)
    out = "%d.%d.%d" % tuple(nums)
    if pre:
        out += "-" + pre
    return out


def is_hex_n(s, n):
    return len(s) == n and all(("0" <= c <= "9") or ("a" <= c <= "f") for c in s)


def url_ok(u0):
    u = u0.strip()
    if not u:
        return False
    if any(c in " \t\n\r" for c in u):
        return False
    # scp-style SSH remote on any git host: user@host:path
    at = u.find("@")
    colon = u.find(":")
    if at > 0 and colon > at + 1 and "://" not in u:
        return colon < len(u) - 1 and "/" not in u[:colon]
    sep = u.find("://")
    if sep > 0:
        scheme = u[:sep]
        if scheme in ("http", "https", "git", "ssh", "file"):
            rest = u[sep + 3:]
            if not rest:
                return False
            if scheme == "file":
                return True
            return rest.find("/") != 0
        return False
    return u.startswith("/")


def _err(errors, line, msg):
    errors.append(("line %d: %s" % (line, msg)) if line > 0 else msg)


def req_str(errors, inst, label, key):
    v = inst.find(key)
    if v is None:
        _err(errors, inst.line, "%s: missing required field '%s'" % (label, key))
        return ""
    if v[0] != "str":
        _err(errors, inst.key_line(key), "%s: field '%s' must be a string" % (label, key))
        return ""
    if v[1].strip() == "":
        _err(errors, inst.key_line(key), "%s: field '%s' must not be empty" % (label, key))
        return ""
    return v[1]


def opt_str(errors, inst, label, key):
    v = inst.find(key)
    if v is None:
        return ""
    if v[0] != "str":
        _err(errors, inst.key_line(key), "%s: field '%s' must be a string" % (label, key))
        return ""
    return v[1]


def check_no_unknown(errors, inst, label, allowed):
    for k, _v, ln in inst.keys:
        if k not in allowed:
            _err(errors, ln, "%s: unknown field '%s' (not in the registry entry schema, specification section 12)" % (label, k))


# ------------------------------------------------------------------
# Ed25519 registry signatures (spec section 9) -- MANDATORY.
#
# Every version must carry public_key + signature
# ("ed25519:<hex>"), signing the canonical payload below; the
# pair is format-checked AND cryptographically verified, the
# publisher must be registered in publishers/ (see
# check_publisher) and the version key must equal the
# registered key. Unsigned versions are rejected. The legacy
# package-level pub_key no longer satisfies the requirement
# (it is still format-checked, and must match the registered
# key when present). tools/spore_index.xh enforces the same
# mandatory rule; publisher-registry enforcement currently
# lives in this mirror (the XPhage validator has no registry
# input yet).
#
# ML-DSA-65 leg (additive, post-quantum): a publisher record
# may carry mldsa_public_key ("mldsa65:" + 3904 hex) and a
# version may carry mldsa_signature ("mldsa65:" + 6618 hex)
# over the same entry payload. When present it must verify
# against the registered ML-DSA key; if no ML-DSA verifier is
# available the entry fails loud instead of passing
# unverified.

def entry_payload(name, version, repository, commit, sha256):
    """Canonical signed bytes (payload version 1), byte-identical
    in XPM, the XPhage validator, this mirror and the site."""
    return ("spore-entry-v1\n"
            "name=%s\nversion=%s\nrepository=%s\n"
            "commit=%s\nsha256=%s\n"
            % (name, version, repository, commit, sha256)).encode("utf-8")


def ed25519_hex(value, n):
    """'ed25519:<n lowercase hex>' -> hex string, or '' if malformed."""
    if not value.startswith("ed25519:"):
        return ""
    hexpart = value[len("ed25519:"):]
    if len(hexpart) != n:
        return ""
    if any(c not in "0123456789abcdef" for c in hexpart):
        return ""
    return hexpart


def ed25519_verify(payload, sig_hex, key_hex):
    """True/False for a well-formed signature/key, or None when no
    Ed25519 implementation is available on this machine.

    Uses the `cryptography` package when installed, else the
    openssl CLI (present on the GitHub ubuntu runners this gate
    runs on, and on most developer machines). Never hand-rolled.
    Returning None lets the caller fail loud instead of silently
    accepting an unverified signed entry."""
    sig = bytes.fromhex(sig_hex)
    key = bytes.fromhex(key_hex)
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PublicKey)
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        pass
    else:
        try:
            Ed25519PublicKey.from_public_bytes(key).verify(sig, payload)
            return True
        except InvalidSignature:
            return False
    openssl = shutil.which("openssl")
    if not openssl:
        return None
    # SubjectPublicKeyInfo DER prefix for Ed25519 (RFC 8410):
    # SEQUENCE { SEQUENCE { OID 1.3.101.112 }, BIT STRING key }.
    spki = bytes.fromhex("302a300506032b6570032100") + key
    tmp = tempfile.mkdtemp(prefix="spore-verify-")
    try:
        key_path = os.path.join(tmp, "key.der")
        sig_path = os.path.join(tmp, "sig.bin")
        msg_path = os.path.join(tmp, "msg.bin")
        with open(key_path, "wb") as fh:
            fh.write(spki)
        with open(sig_path, "wb") as fh:
            fh.write(sig)
        with open(msg_path, "wb") as fh:
            fh.write(payload)
        proc = subprocess.run(
            [openssl, "pkeyutl", "-verify", "-pubin",
             "-inkey", key_path, "-keyform", "DER",
             "-rawin", "-in", msg_path, "-sigfile", sig_path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return proc.returncode == 0
    except OSError:
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def mldsa_hex(value, n):
    """'mldsa65:<n lowercase hex>' -> hex string, or '' if malformed."""
    if not value.startswith("mldsa65:"):
        return ""
    hexpart = value[len("mldsa65:"):]
    if len(hexpart) != n:
        return ""
    if any(c not in "0123456789abcdef" for c in hexpart):
        return ""
    return hexpart


def mldsa_verify(payload, sig_hex, key_hex):
    """True/False for a well-formed ML-DSA-65 signature/key, or
    None when no ML-DSA implementation is available (caller
    must fail loud, never accept unverified).

    Uses the `cryptography` package's ML-DSA support when
    installed. The public-key class name/shape is probed
    defensively because ML-DSA support is recent; an
    unrecognised API shape also returns None (fail loud)
    rather than guessing. Never hand-rolled."""
    try:
        from cryptography.hazmat.primitives.asymmetric import mldsa
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        return None
    cls = None
    for attr in ("MLDSA65PublicKey", "MLDsa65PublicKey",
                 "MLDSA65PublicKey".lower()):
        cls = getattr(mldsa, attr, None)
        if cls is not None:
            break
    if cls is None:
        for attr in dir(mldsa):
            if "65" in attr and "public" in attr.lower():
                cls = getattr(mldsa, attr)
                break
    if cls is None:
        return None
    sig = bytes.fromhex(sig_hex)
    key = bytes.fromhex(key_hex)
    pub = None
    for make in (lambda: cls.from_public_bytes(key),
                 lambda: cls(key)):
        try:
            pub = make()
            break
        except Exception:
            pub = None
    if pub is None or not hasattr(pub, "verify"):
        return None
    try:
        pub.verify(sig, payload)
        return True
    except InvalidSignature:
        return False
    except Exception:
        return False


# ------------------------------------------------------------------
# Publisher registry (publishers/<id>.toml)
#
# One self-signed identity record per publisher:
#
#   [publisher]
#   id                 = "aeoncorex-lab"   (lowercase username,
#                                           == file name stem)
#   name               = "AeonCoreX-Lab"   (username as written
#                                           in repository URLs)
#   identity_url       = "https://github.com/AeonCoreX-Lab"
#   public_key         = "ed25519:<64 hex>"
#   trust_level        = "official"
#   identity_signature = "ed25519:<128 hex>"  (self-signed over
#                                           publisher_payload)
#   mldsa_public_key   = "mldsa65:<3904 hex>" (optional)
#
# A package's [package] publisher must resolve (case-
# insensitively) to a registered id, every version's
# public_key must equal the registered key, and a package may
# not claim a higher trust_level than its publisher record.
# Key rotation therefore means updating the publisher record
# (maintainer-reviewed) before publishing with the new key.

TRUST_RANK = {"experimental": 0, "community": 1,
              "verified": 2, "official": 3}


def publisher_payload(rec):
    """Canonical self-signed identity bytes (payload version 1)."""
    out = ("spore-publisher-v1\n"
           "id=%s\nname=%s\nidentity_url=%s\n"
           "public_key=%s\ntrust_level=%s\n"
           % (rec.get("id", ""), rec.get("name", ""),
              rec.get("identity_url", ""), rec.get("public_key", ""),
              rec.get("trust_level", "")))
    if rec.get("mldsa_public_key"):
        out += "mldsa_public_key=%s\n" % rec["mldsa_public_key"]
    return out.encode("utf-8")


def check_publisher(filename, text):
    """Validate one publishers/<id>.toml record.
    Returns (record_dict_or_None, [error strings])."""
    errors = []
    if not filename.endswith(".toml"):
        return None, ["file name '%s' does not end in .toml" % filename]
    stem = filename[:-5]
    insts, perrors = parse(text)
    errors.extend(perrors)
    if perrors:
        return None, errors
    pub_insts = []
    for inst in insts:
        if inst.sec == "publisher" and not inst.is_array:
            pub_insts.append(inst)
        elif inst.sec == "" and not inst.keys:
            continue
        else:
            _err(errors, inst.line,
                 "unknown section '[%s]' (publisher records contain "
                 "a single [publisher] section only)" % inst.sec)
    if not pub_insts:
        errors.append("missing [publisher] section")
        return None, errors
    if len(pub_insts) > 1:
        _err(errors, pub_insts[1].line, "duplicate [publisher] section")
    inst = pub_insts[0]
    check_no_unknown(errors, inst, "[publisher]",
                     {"id", "name", "identity_url", "public_key",
                      "trust_level", "identity_signature",
                      "mldsa_public_key"})
    rec = {}
    for key in ("id", "name", "identity_url", "public_key",
                "trust_level", "identity_signature"):
        rec[key] = req_str(errors, inst, "[publisher]", key)
    rec["mldsa_public_key"] = opt_str(errors, inst, "[publisher]",
                                      "mldsa_public_key")
    if rec["id"]:
        if rec["id"] != stem:
            _err(errors, inst.key_line("id"),
                 "[publisher] id '%s' does not match the file name "
                 "'%s' (the record file is publishers/<id>.toml)"
                 % (rec["id"], filename))
        if rec["id"] != rec["id"].lower() or \
                not valid_publisher_username(rec["id"]):
            _err(errors, inst.key_line("id"),
                 "[publisher] id '%s' must be the lowercase "
                 "profile/organisation username" % rec["id"])
    if rec["name"] and not valid_publisher_username(rec["name"]):
        _err(errors, inst.key_line("name"),
             "[publisher] name '%s' must be the profile or "
             "organisation username (no spaces), not a display name"
             % rec["name"])
    if rec["name"] and rec["id"] and \
            rec["name"].lower() != rec["id"]:
        _err(errors, inst.key_line("name"),
             "[publisher] name '%s' does not match id '%s' "
             "(name is the username as written in repository URLs)"
             % (rec["name"], rec["id"]))
    if rec["identity_url"]:
        if not rec["identity_url"].startswith("https://") or \
                not url_ok(rec["identity_url"]):
            _err(errors, inst.key_line("identity_url"),
                 "[publisher] identity_url '%s' must be an https:// "
                 "profile/organisation URL" % rec["identity_url"])
        else:
            tail = rec["identity_url"].rstrip("/").rsplit("/", 1)[-1]
            if rec["id"] and tail.lower() != rec["id"]:
                _err(errors, inst.key_line("identity_url"),
                     "[publisher] identity_url '%s' does not end "
                     "with the publisher id '%s'"
                     % (rec["identity_url"], rec["id"]))
    if rec["public_key"] and not ed25519_hex(rec["public_key"], 64):
        _err(errors, inst.key_line("public_key"),
             "[publisher] public_key must be an Ed25519 public key "
             "('ed25519:' followed by 64 lowercase hex characters)")
    if rec["identity_signature"] and \
            not ed25519_hex(rec["identity_signature"], 128):
        _err(errors, inst.key_line("identity_signature"),
             "[publisher] identity_signature must be an Ed25519 "
             "signature ('ed25519:' followed by 128 lowercase hex "
             "characters)")
    if rec["trust_level"] and rec["trust_level"] not in TRUST_RANK:
        _err(errors, inst.key_line("trust_level"),
             "[publisher] trust_level '%s' must be one of official, "
             "verified, community, experimental" % rec["trust_level"])
    if rec["mldsa_public_key"] and \
            not mldsa_hex(rec["mldsa_public_key"], 3904):
        _err(errors, inst.key_line("mldsa_public_key"),
             "[publisher] mldsa_public_key must be an ML-DSA-65 "
             "public key ('mldsa65:' followed by 3904 lowercase "
             "hex characters)")
    if (ed25519_hex(rec["public_key"], 64)
            and ed25519_hex(rec["identity_signature"], 128)
            and rec["id"] and rec["name"] and rec["identity_url"]
            and rec["trust_level"]):
        verdict = ed25519_verify(
            publisher_payload(rec),
            ed25519_hex(rec["identity_signature"], 128),
            ed25519_hex(rec["public_key"], 64))
        if verdict is None:
            _err(errors, inst.key_line("identity_signature"),
                 "[publisher] cannot verify identity_signature for "
                 "'%s': no cryptography package or openssl CLI "
                 "available on this machine" % rec["id"])
        elif not verdict:
            _err(errors, inst.key_line("identity_signature"),
                 "[publisher] identity_signature verification "
                 "failed for '%s' (the record is not self-signed "
                 "by its registered key; possible tampering)"
                 % rec["id"])
    return (rec if not errors else None), errors


def load_publishers_dir(pubdir):
    """Load publishers/. Returns (records_by_id, errors, checked).
    A missing directory is an error: registration is mandatory,
    so an index without a publisher registry cannot validate."""
    records = {}
    errors = []
    checked = 0
    if not os.path.isdir(pubdir):
        return records, ["publishers/: publisher registry missing "
                         "(expected %s; every publisher must be "
                         "registered and signing is mandatory)"
                         % pubdir], 0
    try:
        names = sorted(os.listdir(pubdir))
    except OSError as e:
        return records, ["publishers/: cannot list %s: %s"
                         % (pubdir, e)], 0
    seen_keys = {}
    for name in names:
        path = os.path.join(pubdir, name)
        if name.startswith("."):
            continue
        if os.path.isdir(path) or not name.endswith(".toml"):
            errors.append("publishers/%s: unexpected entry "
                          "(one <id>.toml record per publisher)" % name)
            continue
        checked += 1
        try:
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
        except OSError as e:
            errors.append("publishers/%s: cannot read: %s" % (name, e))
            continue
        rec, errs = check_publisher(name, text)
        for e in errs:
            errors.append("publishers/%s: %s" % (name, e))
        if rec is None:
            continue
        if rec["id"] in records:
            errors.append("publishers/%s: duplicate publisher id "
                          "'%s'" % (name, rec["id"]))
            continue
        other = seen_keys.get(rec["public_key"])
        if other is not None:
            errors.append("publishers/%s: public_key already "
                          "registered to publisher '%s' (one key, "
                          "one publisher identity)" % (name, other))
            continue
        seen_keys[rec["public_key"]] = rec["id"]
        records[rec["id"]] = rec
        print("publishers/%s: ok" % name)
    return records, errors, checked


def check_entry(filename, text, publishers=None):
    """Returns a list of error strings (empty when valid).

    publishers: records_by_id from load_publishers_dir. When
    given (every CLI path gives it), the package publisher
    must be registered and every version key must match the
    registered key. Mandatory signing is enforced either way.
    """
    errors = []
    if not filename.endswith(".toml"):
        return ["file name '%s' does not end in .toml" % filename]
    stem = filename[:-5]
    if not valid_pkg_name(stem):
        errors.append("file name '%s': '%s' is not a valid package name (lowercase letter, then lowercase letters, digits, '-' or '_')" % (filename, stem))
    insts, perrors = parse(text)
    errors.extend(perrors)
    if perrors:
        return errors

    pkg_insts, docs_insts, ver_insts = [], [], []
    for inst in insts:
        if inst.sec == "":
            for k, _v, ln in inst.keys:
                _err(errors, ln, "key '%s' outside any section (entries must start with [package])" % k)
        elif inst.sec == "package" and not inst.is_array:
            pkg_insts.append(inst)
        elif inst.sec == "docs" and not inst.is_array:
            docs_insts.append(inst)
        elif inst.sec == "versions" and inst.is_array:
            ver_insts.append(inst)
        else:
            _err(errors, inst.line, "unknown section '[%s]' (entries contain [package], [docs] and [[versions]] only)" % inst.sec)
    if not pkg_insts:
        errors.append("missing [package] section")
    if len(pkg_insts) > 1:
        _err(errors, pkg_insts[1].line, "duplicate [package] section")
    if len(docs_insts) > 1:
        _err(errors, docs_insts[1].line, "duplicate [docs] section")
    if not ver_insts:
        errors.append("no [[versions]] entries (a package must publish at least one version)")

    pkg_name = ""
    pkg_repo = ""
    pkg_pub_key = ""
    pkg_publisher = ""
    pkg_trust = ""
    publisher_rec = None
    if pkg_insts:
        pkg = pkg_insts[0]
        check_no_unknown(errors, pkg, "[package]",
                         {"name", "description", "repository", "publisher", "pub_key",
                          "license", "keywords", "homepage", "trust_level", "stats_url"})
        name = req_str(errors, pkg, "[package]", "name")
        pkg_name = name
        if name and name != stem:
            _err(errors, pkg.key_line("name"),
                 "[package] name '%s' does not match the file name '%s'" % (name, filename))
        req_str(errors, pkg, "[package]", "description")
        repo = req_str(errors, pkg, "[package]", "repository")
        pkg_repo = repo
        if repo and not url_ok(repo):
            _err(errors, pkg.key_line("repository"),
                 "[package] repository '%s' is not a well-formed repository URL" % repo)
        req_str(errors, pkg, "[package]", "license")
        publisher = req_str(errors, pkg, "[package]", "publisher")
        pkg_publisher = publisher
        owner = repo_owner(repo)
        if publisher and owner and owner.lower() != publisher.lower():
            _err(errors, pkg.key_line("publisher"),
                 "[package] publisher '%s' does not match the repository owner '%s' in repository '%s' (publisher must be the profile or organisation username that owns the declared repository)"
                 % (publisher, owner, repo))
        if publisher and not valid_publisher_username(publisher):
            _err(errors, pkg.key_line("publisher"),
                 "[package] publisher '%s' must be your profile or organisation username (letters, digits, '-', '_' or '.'; no spaces), not a personal or organisation display name" % publisher)
        pub_key = opt_str(errors, pkg, "[package]", "pub_key")
        pkg_pub_key = pub_key
        if pub_key and not ed25519_hex(pub_key, 64):
            _err(errors, pkg.key_line("pub_key"),
                 "[package] pub_key must be an Ed25519 public key "
                 "('ed25519:' followed by 64 lowercase hex characters)")
        homepage = opt_str(errors, pkg, "[package]", "homepage")
        if homepage and not url_ok(homepage):
            _err(errors, pkg.key_line("homepage"),
                 "[package] homepage '%s' is not a well-formed URL" % homepage)
        stats_url = opt_str(errors, pkg, "[package]", "stats_url")
        if stats_url and not stats_url.startswith("https://"):
            _err(errors, pkg.key_line("stats_url"),
                 "[package] stats_url '%s' must be an https:// URL serving download-count JSON (see guides/self-hosted-download-counts.md)" % stats_url)
        trust = opt_str(errors, pkg, "[package]", "trust_level")
        pkg_trust = trust
        if trust and trust not in ("official", "verified", "community", "experimental"):
            _err(errors, pkg.key_line("trust_level"),
                 "[package] trust_level '%s' must be one of official, verified, community, experimental" % trust)
        kw = pkg.find("keywords")
        if kw is not None:
            if kw[0] != "arr" or any(el[0] != "str" for el in kw[1]):
                _err(errors, pkg.key_line("keywords"),
                     "[package] keywords must be an array of strings")

    if publishers is not None and pkg_publisher:
        publisher_rec = publishers.get(pkg_publisher.lower())
        if publisher_rec is None:
            _err(errors, pkg_insts[0].key_line("publisher")
                 if pkg_insts else 0,
                 "[package] publisher '%s' is not registered in "
                 "publishers/ (registration is mandatory: add a "
                 "self-signed publishers/%s.toml record, "
                 "maintainer-reviewed, before publishing)"
                 % (pkg_publisher, pkg_publisher.lower()))
        else:
            if pkg_pub_key and \
                    pkg_pub_key != publisher_rec["public_key"]:
                _err(errors, pkg_insts[0].key_line("pub_key"),
                     "[package] pub_key does not match the "
                     "registered key for publisher '%s'"
                     % pkg_publisher)
            if pkg_trust in TRUST_RANK and \
                    TRUST_RANK[pkg_trust] > \
                    TRUST_RANK.get(publisher_rec["trust_level"], -1):
                _err(errors, pkg_insts[0].key_line("trust_level"),
                     "[package] trust_level '%s' exceeds publisher "
                     "'%s' registered trust_level '%s'"
                     % (pkg_trust, pkg_publisher,
                        publisher_rec["trust_level"]))

    if docs_insts:
        docs = docs_insts[0]
        opt_str(errors, docs, "[docs]", "path")
        pages = docs.find("pages")
        if pages is not None:
            if pages[0] != "arr":
                _err(errors, docs.key_line("pages"),
                     "[docs] pages must be an array of inline tables")
            else:
                for pg in pages[1]:
                    if pg[0] != "tbl":
                        _err(errors, docs.key_line("pages"),
                             "[docs] each page must be an inline table { title, file, order }")
                        continue
                    fields = dict(pg[1])
                    title = fields.get("title")
                    filev = fields.get("file")
                    order = fields.get("order")
                    bad = False
                    if title is None or title[0] != "str" or title[1].strip() == "":
                        bad = True
                    if filev is None or filev[0] != "str" or filev[1].strip() == "":
                        bad = True
                    if order is not None and order[0] != "int":
                        bad = True
                    if bad:
                        _err(errors, docs.key_line("pages"),
                             "[docs] each page needs a non-empty string 'title' and 'file' (and an integer 'order' when present)")

    vallowed = {"version", "tag", "commit", "docs_commit", "sha256",
                "xphage_min", "yanked", "yanked_reason",
                "public_key", "signature", "mldsa_signature"}
    seen_norm = set()
    for n, vinst in enumerate(ver_insts, 1):
        label = "[[versions]] #%d" % n
        check_no_unknown(errors, vinst, label, vallowed)
        ver = req_str(errors, vinst, label, "version")
        if ver:
            norm = ver_normalised(ver)
            if norm is None:
                _err(errors, vinst.key_line("version"),
                     "%s: version '%s' is malformed (expected e.g. \"1.0.0\", with optional -prerelease/+build)" % (label, ver))
            elif norm in seen_norm:
                _err(errors, vinst.key_line("version"),
                     "%s: duplicate version '%s'" % (label, ver))
            else:
                seen_norm.add(norm)
        commit = req_str(errors, vinst, label, "commit")
        if commit and not is_hex_n(commit, 40):
            _err(errors, vinst.key_line("commit"),
                 "%s: commit must be a full 40-character lowercase hex git hash" % label)
        sha = req_str(errors, vinst, label, "sha256")
        if sha and not is_hex_n(sha, 64):
            _err(errors, vinst.key_line("sha256"),
                 "%s: sha256 must be 64 lowercase hex characters" % label)
        opt_str(errors, vinst, label, "tag")
        dcommit = opt_str(errors, vinst, label, "docs_commit")
        if dcommit and not is_hex_n(dcommit, 40):
            _err(errors, vinst.key_line("docs_commit"),
                 "%s: docs_commit must be a full 40-character lowercase hex git hash" % label)
        xmin = opt_str(errors, vinst, label, "xphage_min")
        if xmin and ver_normalised(xmin) is None:
            _err(errors, vinst.key_line("xphage_min"),
                 "%s: xphage_min '%s' is not a well-formed version" % (label, xmin))
        yanked = False
        yv = vinst.find("yanked")
        if yv is not None:
            if yv[0] != "bool":
                _err(errors, vinst.key_line("yanked"), "%s: yanked must be a boolean" % label)
            else:
                yanked = yv[1]
        reason = opt_str(errors, vinst, label, "yanked_reason")
        if yanked and reason.strip() == "":
            _err(errors, vinst.key_line("yanked"),
                 "%s: version '%s' is yanked but gives no yanked_reason (specification section 9)" % (label, ver))
        pubk = opt_str(errors, vinst, label, "public_key")
        sig = opt_str(errors, vinst, label, "signature")
        msig = opt_str(errors, vinst, label, "mldsa_signature")
        if pubk and not ed25519_hex(pubk, 64):
            _err(errors, vinst.key_line("public_key"),
                 "%s: public_key must be an Ed25519 public key "
                 "('ed25519:' followed by 64 lowercase hex characters)" % label)
        if sig and not ed25519_hex(sig, 128):
            _err(errors, vinst.key_line("signature"),
                 "%s: signature must be an Ed25519 signature "
                 "('ed25519:' followed by 128 lowercase hex characters)" % label)
        if not pubk or not sig:
            _err(errors, vinst.line,
                 "%s: public_key and signature are mandatory and "
                 "must appear together (signing is mandatory; "
                 "unsigned versions are rejected)" % label)
        if publisher_rec is not None and pubk and \
                pubk != publisher_rec["public_key"]:
            _err(errors, vinst.key_line("public_key"),
                 "%s: public_key does not match the registered "
                 "key for publisher '%s' (key rotation requires "
                 "updating publishers/%s.toml first, "
                 "maintainer-reviewed)"
                 % (label, pkg_publisher, pkg_publisher.lower()))
        payload = None
        if pkg_name and ver and pkg_repo and commit and sha:
            payload = entry_payload(pkg_name, ver, pkg_repo,
                                    commit, sha)
        if (sig and ed25519_hex(pubk, 64) and ed25519_hex(sig, 128)
                and payload is not None):
            verdict = ed25519_verify(payload, ed25519_hex(sig, 128),
                                     ed25519_hex(pubk, 64))
            if verdict is None:
                _err(errors, vinst.key_line("signature"),
                     "%s: cannot verify Ed25519 signature for '%s' %s: "
                     "no cryptography package or openssl CLI available "
                     "on this machine" % (label, pkg_name, ver))
            elif not verdict:
                _err(errors, vinst.key_line("signature"),
                     "%s: Ed25519 signature verification failed for "
                     "'%s' %s (the entry does not match its signature; "
                     "possible tampering)" % (label, pkg_name, ver))
        if msig:
            if not mldsa_hex(msig, 6618):
                _err(errors, vinst.key_line("mldsa_signature"),
                     "%s: mldsa_signature must be an ML-DSA-65 "
                     "signature ('mldsa65:' followed by 6618 "
                     "lowercase hex characters)" % label)
            elif publishers is not None and \
                    not (publisher_rec or {}).get("mldsa_public_key"):
                _err(errors, vinst.key_line("mldsa_signature"),
                     "%s: mldsa_signature present but publisher "
                     "'%s' has no registered mldsa_public_key "
                     "(add it to publishers/%s.toml, bound by the "
                     "identity_signature)"
                     % (label, pkg_publisher, pkg_publisher.lower()))
            elif payload is not None and publisher_rec is not None:
                mkey = publisher_rec["mldsa_public_key"]
                if not mldsa_hex(mkey, 3904):
                    _err(errors, vinst.key_line("mldsa_signature"),
                         "%s: registered mldsa_public_key for "
                         "publisher '%s' is malformed ('mldsa65:' "
                         "followed by 3904 lowercase hex characters)"
                         % (label, pkg_publisher))
                else:
                    verdict = mldsa_verify(
                        payload, mldsa_hex(msig, 6618),
                        mldsa_hex(mkey, 3904))
                    if verdict is None:
                        _err(errors, vinst.key_line("mldsa_signature"),
                             "%s: cannot verify ML-DSA signature "
                             "for '%s' %s: no cryptography mldsa "
                             "implementation available on this "
                             "machine (failing loud rather than "
                             "accepting unverified)"
                             % (label, pkg_name, ver))
                    elif not verdict:
                        _err(errors, vinst.key_line("mldsa_signature"),
                             "%s: ML-DSA signature verification "
                             "failed for '%s' %s (the entry does "
                             "not match its mldsa_signature; "
                             "possible tampering)"
                             % (label, pkg_name, ver))
    return errors



# ------------------------------------------------------------------
# Namespace protection, key revocation (security hardening)
# ------------------------------------------------------------------
WARNINGS = []
RESERVED_NAMES = {"xphage","xpm","spore","xforge","std","stdlib","core","official","admin","security","registry","aeoncorex"}
_CONFUSABLE = {"0":"o","1":"l","3":"e","5":"s","7":"t","@":"a","$":"s"}
def name_skeleton(name):
    n = unicodedata.normalize("NFKC", name).lower()
    n = "".join(_CONFUSABLE.get(c,c) for c in n if c not in "-_")
    return n.replace("rn","m").replace("vv","w")
def damerau(a,b):
    la,lb=len(a),len(b); d=[[0]*(lb+1) for _ in range(la+1)]
    for i in range(la+1): d[i][0]=i
    for j in range(lb+1): d[0][j]=j
    for i in range(1,la+1):
        for j in range(1,lb+1):
            cost=0 if a[i-1]==b[j-1] else 1
            d[i][j]=min(d[i-1][j]+1,d[i][j-1]+1,d[i-1][j-1]+cost)
            if i>1 and j>1 and a[i-1]==b[j-2] and a[i-2]==b[j-1]:
                d[i][j]=min(d[i][j],d[i-2][j-2]+1)
    return d[la][lb]
def cross_package_checks(entries):
    """entries: {name: text}. Returns errors; appends WARNINGS.
    Similarity alone never rejects; identical confusable skeleton
    or reserved name does."""
    errors=[]; names=sorted(entries)
    for n in names:
        if any(unicodedata.category(c).startswith("C") for c in n):
            errors.append("%s: invisible/control Unicode in package name" % n)
        if n in RESERVED_NAMES and 'trust_level = "official"' not in entries[n]:
            errors.append("%s: reserved package name (maintainer approval and official trust required)" % n)
    for i,a in enumerate(names):
        for b in names[i+1:]:
            if name_skeleton(a)==name_skeleton(b):
                errors.append("confusable package names '%s' and '%s' (same lookalike skeleton)" % (a,b)); continue
            dist=damerau(a,b)
            if (max(len(a),len(b))>=4 and dist<=1) or (max(len(a),len(b))>=8 and dist<=2):
                WARNINGS.append("possible typosquat: '%s' is edit-distance %d from '%s'; extra maintainer review required" % (b,dist,a))
    return errors
def load_revocations(pkgdir):
    for cand in (os.path.join(os.path.dirname(os.path.abspath(pkgdir)),"security","revocations.json"),
                 os.path.join(os.path.abspath(pkgdir),"..","security","revocations.json")):
        try:
            with open(cand,encoding="utf-8") as fh: data=json.load(fh)
            return {r["public_key"]:r for r in data.get("revocations",[]) if r.get("public_key")}
        except (OSError,ValueError,KeyError,TypeError):
            continue
    return {}
def revocation_errors(entries, revoked):
    import re; errors=[]
    for name,text in entries.items():
        for block in re.split(r"\[\[versions\]\]",text)[1:]:
            ver=re.search(r'version\s*=\s*"([^"]+)"',block)
            key=re.search(r'public_key\s*=\s*"([^"]+)"',block)
            yanked=bool(re.search(r'yanked\s*=\s*true',block))
            if key and key.group(1) in revoked and not yanked:
                r=revoked[key.group(1)]
                errors.append("%s %s: signing key revoked (%s, %s); yank this version and re-release with a rotated key" % (name, ver.group(1) if ver else "?", r.get("revoked_at",""), r.get("reason","")))
        keys=set(re.findall(r'public_key\s*=\s*"([^"]+)"',text))
        if len(keys)>1:
            WARNINGS.append("%s: multiple signing keys across versions; verify key rotation was authorised" % name)
    return errors

# ------------------------------------------------------------------
# Driver
# ------------------------------------------------------------------


def validate_packages_dir(pkgdir, display_prefix):
    """Validate every entry in a packages/ directory.
    Returns (checked_count, error_count)."""
    checked = 0
    nerrors = 0
    entries = {}
    pubdir = os.path.join(os.path.dirname(os.path.abspath(pkgdir)),
                          "publishers")
    publishers, pub_errors, _pub_checked = load_publishers_dir(pubdir)
    for e in pub_errors:
        print("error: %s" % e, file=sys.stderr)
    nerrors += len(pub_errors)
    try:
        names = sorted(os.listdir(pkgdir))
    except OSError as e:
        print("validate_package.py: error: cannot list %s: %s" % (pkgdir, e),
              file=sys.stderr)
        return (0, -1)
    for name in names:
        path = os.path.join(pkgdir, name)
        disp = "%s/%s" % (display_prefix, name)
        if name.startswith("."):
            continue
        if os.path.isdir(path):
            print("%s: error: unexpected directory in packages/ (one TOML file per package)" % disp,
                  file=sys.stderr)
            nerrors += 1
            continue
        if not name.endswith(".toml"):
            print("%s: error: unexpected file in packages/ (one TOML file per package)" % disp,
                  file=sys.stderr)
            nerrors += 1
            continue
        checked += 1
        try:
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
        except OSError as e:
            print("%s: error: cannot read: %s" % (disp, e), file=sys.stderr)
            nerrors += 1
            continue
        entries[name[:-5]] = text
        errs = check_entry(name, text, publishers)
        if errs:
            for e in errs:
                print("%s: error: %s" % (disp, e), file=sys.stderr)
            nerrors += len(errs)
        else:
            print("%s: ok" % disp)
    for e in cross_package_checks(entries) + revocation_errors(entries, load_revocations(pkgdir)):
        print("security: error: %s" % e, file=sys.stderr); nerrors += 1
    for w in WARNINGS:
        print("security: warning: %s" % w, file=sys.stderr)
    return (checked, nerrors)


def main(argv):
    paths = argv[1:] or ["."]
    total_checked = 0
    total_errors = 0
    for path in paths:
        if os.path.isfile(path):
            name = os.path.basename(path)
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    text = fh.read()
            except OSError as e:
                print("validate_package.py: error: cannot read %s: %s" % (path, e),
                      file=sys.stderr)
                return 2
            publishers = {}
            anc = os.path.dirname(os.path.abspath(path))
            for _ in range(6):
                cand = os.path.join(anc, "publishers")
                if os.path.isdir(cand):
                    publishers, pub_errors, _n = \
                        load_publishers_dir(cand)
                    for e in pub_errors:
                        print("error: %s" % e, file=sys.stderr)
                    total_errors += len(pub_errors)
                    break
                parent = os.path.dirname(anc)
                if parent == anc:
                    break
                anc = parent
            else:
                publishers = {}
            if not publishers and not os.path.isdir(
                    os.path.join(anc, "publishers")):
                # No registry found near the entry: registration
                # cannot be verified, so this cannot pass.
                print("%s: error: no publishers/ registry found "
                      "near this entry; publisher registration "
                      "cannot be verified (validate the index "
                      "root instead)" % path, file=sys.stderr)
                total_errors += 1
            errs = check_entry(name, text, publishers)
            total_checked += 1
            if errs:
                for e in errs:
                    print("%s: error: %s" % (path, e), file=sys.stderr)
                total_errors += len(errs)
            else:
                print("%s: ok" % path)
            continue
        pkgdir = os.path.join(path, "packages")
        if os.path.isdir(pkgdir):
            checked, nerrors = validate_packages_dir(pkgdir, "packages")
            if nerrors < 0:
                return 2
            total_checked += checked
            total_errors += nerrors
            continue
        if os.path.isdir(path) and any(f.endswith(".toml") for f in os.listdir(path)):
            checked, nerrors = validate_packages_dir(path, os.path.basename(
                os.path.normpath(path)))
            if nerrors < 0:
                return 2
            total_checked += checked
            total_errors += nerrors
            continue
        print("validate_package.py: error: no packages/ directory under '%s' (not a Spore index?)" % path,
              file=sys.stderr)
        return 2
    print("validate_package.py: %d package(s) checked, %d error(s)"
          % (total_checked, total_errors))
    return 1 if total_errors > 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
