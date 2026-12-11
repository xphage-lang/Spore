#!/bin/sh
# Spore end-to-end tests.
#
# Fully offline: the index is a local git clone of this
# repository, the demo package is a local file:// repository,
# and publishing uses the real XPM binary. Requires:
#   * an xphage compiler: $XPHAGE_HOME must point at a
#     compiler tree with build/llvm/xphage or build/std/xphage
#     (or set SPORE_XPHAGE)
#   * the XPM binary: $SPORE_XPM_BIN (default
#     ~/workspace/xpm/bin/xpm)
#
# Prints PASS/FAIL per step; exits non-zero if any step fails.
# The scratch directory is kept (and printed) on failure.

set -u
REPO=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
SPORE="$REPO/spore"
PYVAL="python3 $REPO/scripts/validate_package.py"
if [ -z "${XPHAGE_HOME:-}" ]; then
    XPHAGE_HOME="$HOME/workspace/xphage_analysis/X-Phage"
fi
export XPHAGE_HOME
if [ ! -x "$XPHAGE_HOME/build/llvm/xphage" ] && [ ! -x "$XPHAGE_HOME/build/std/xphage" ]; then
    echo "FAIL: no xphage compiler under $XPHAGE_HOME (set XPHAGE_HOME)"
    exit 1
fi
XPM_BIN="${SPORE_XPM_BIN:-$HOME/workspace/xpm/bin/xpm}"
if [ ! -x "$XPM_BIN" ]; then
    echo "FAIL: no XPM binary at $XPM_BIN (set SPORE_XPM_BIN)"
    exit 1
fi

TMP=$(mktemp -d /tmp/spore-e2e.XXXXXX)
export XPM_CACHE_DIR="$TMP/cache"
echo "spore e2e scratch: $TMP"
FAILN=0
PASSN=0

say_pass() { PASSN=$((PASSN + 1)); echo "PASS: $1"; }
say_fail() { FAILN=$((FAILN + 1)); echo "FAIL: $1"; }

# expect_ok <desc> <cmd...>
expect_ok() {
    desc=$1; shift
    if "$@" >/dev/null 2>&1; then say_pass "$desc"; else say_fail "$desc"; fi
}

# expect_out <desc> <substring> <cmd...>
expect_out() {
    desc=$1; want=$2; shift 2
    out=$("$@" 2>&1) && rc=0 || rc=$?
    if [ $rc -eq 0 ] && printf '%s' "$out" | grep -qF "$want"; then
        say_pass "$desc"
    else
        say_fail "$desc (rc=$rc; wanted '$want'; got: $(printf '%s' "$out" | tail -3))"
    fi
}

# expect_reject <desc> <substring> <cmd...>
# The command must fail AND its combined output must mention
# the substring (the precise error).
expect_reject() {
    desc=$1; want=$2; shift 2
    out=$("$@" 2>&1) && rc=0 || rc=$?
    if [ $rc -ne 0 ] && printf '%s' "$out" | grep -qF "$want"; then
        say_pass "$desc"
    else
        say_fail "$desc (rc=$rc; wanted rejection mentioning '$want'; got: $(printf '%s' "$out" | tail -3))"
    fi
}

check_file() {
    if [ -f "$2" ]; then say_pass "$1"; else say_fail "$1 (missing file $2)"; fi
}

gitc() { git -c user.email=e2e@spore.test -c user.name="spore e2e" "$@"; }

# ---------- 1. the pristine index validates ----------
expect_out "pristine index validates (XPhage validator)" \
    "0 package(s) checked, 0 error(s)" "$SPORE" validate "$REPO"
expect_out "pristine index validates (Python mirror)" \
    "0 package(s) checked, 0 error(s)" $PYVAL "$REPO"
expect_out "committed site says the registry is empty" \
    "No packages have been published yet" grep -F "No packages have been published yet" "$REPO/docs/index.html"

# ---------- 2. a local clone of the index ----------
git clone -q "$REPO" "$TMP/index"
IDX="$TMP/index"
check_file "clone has packages/" "$IDX/packages/.gitkeep"

# ---------- 3. the example entry validates and renders ----------
cp "$REPO/examples/example-package.toml" "$IDX/packages/example-lib.toml"
expect_out "example entry validates (XPhage validator)" \
    "1 package(s) checked, 0 error(s)" "$SPORE" validate "$IDX"
expect_out "example entry validates (Python mirror)" \
    "1 package(s) checked, 0 error(s)" $PYVAL "$IDX"
expect_ok "gensite renders the example entry" "$SPORE" gensite "$IDX" "$TMP/site0"
expect_out "example package appears on the site index" \
    "example-lib" grep -F "example-lib" "$TMP/site0/index.html"
expect_out "example package page shows its docs pages" \
    "Getting Started" grep -F "Getting Started" "$TMP/site0/packages/example-lib.html"
rm "$IDX/packages/example-lib.toml"

# ---------- 4. a demo library package ----------
cd "$TMP"
"$XPM_BIN" new greeter --lib >/dev/null
cat > "$TMP/greeter/xpm.toml" <<EOF
[package]
name = "greeter"
version = "0.1.0"
description = "Demo greeting library"
authors = ["Spore E2E"]
license = "MIT"
edition = "2025"
repository = "file://$TMP/greeter"

[dependencies]

[lib]
path = "src/lib.xh"
EOF
cd "$TMP/greeter"
git init -q .
gitc add -A
gitc commit -qm "greeter 0.1.0"
gitc tag v0.1.0

# ---------- 5. publish into the cloned index with real XPM ----------
expect_out "xpm publish into the cloned index" \
    "published greeter 0.1.0" "$XPM_BIN" publish --index="$IDX"
check_file "index entry written" "$IDX/packages/greeter.toml"

# ---------- 6. the published index re-validates ----------
expect_out "published index validates (XPhage validator)" \
    "1 package(s) checked, 0 error(s)" "$SPORE" validate "$IDX"
expect_out "published index validates (Python mirror)" \
    "1 package(s) checked, 0 error(s)" $PYVAL "$IDX"
expect_out "validator defaults to the cwd index" \
    "1 package(s) checked, 0 error(s)" sh -c "cd \"$IDX\" && \"$SPORE\" validate"

ENTRY="$IDX/packages/greeter.toml"
cp "$ENTRY" "$TMP/greeter.toml.good"

# ---------- 7. corruption: bad checksum ----------
sed -i -E 's/^(sha256 = ")[0-9a-f]/\1g/' "$ENTRY"
expect_reject "bad checksum rejected (XPhage validator)" "sha256" "$SPORE" validate "$IDX"
expect_reject "bad checksum rejected (Python mirror)" "sha256" $PYVAL "$IDX"
cp "$TMP/greeter.toml.good" "$ENTRY"

# ---------- 8. corruption: missing required field ----------
sed -i '/^license = /d' "$ENTRY"
expect_reject "missing license rejected (XPhage validator)" "license" "$SPORE" validate "$IDX"
expect_reject "missing license rejected (Python mirror)" "license" $PYVAL "$IDX"
cp "$TMP/greeter.toml.good" "$ENTRY"

# ---------- 9. corruption: duplicate version ----------
cat >> "$ENTRY" <<'EOF'

[[versions]]
version = "0.1.0"
tag = "v0.1.0"
commit = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
docs_commit = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
sha256 = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
xphage_min = "0.1.0"
yanked = false
EOF
expect_reject "duplicate version rejected (XPhage validator)" "duplicate version" "$SPORE" validate "$IDX"
expect_reject "duplicate version rejected (Python mirror)" "duplicate version" $PYVAL "$IDX"
cp "$TMP/greeter.toml.good" "$ENTRY"

# ---------- 10. corruption: name/file mismatch ----------
cp "$ENTRY" "$IDX/packages/wrongname.toml"
expect_reject "name/file mismatch rejected (XPhage validator)" "does not match" "$SPORE" validate "$IDX"
expect_reject "name/file mismatch rejected (Python mirror)" "does not match" $PYVAL "$IDX"
rm "$IDX/packages/wrongname.toml"
expect_out "index valid again after corruptions are reverted" \
    "1 package(s) checked, 0 error(s)" "$SPORE" validate "$IDX"

# ---------- 11. the site shows the published package ----------
expect_ok "gensite on the published index" "$SPORE" gensite "$IDX" "$TMP/site"
expect_out "demo package appears on the site index" \
    "greeter" grep -F "greeter" "$TMP/site/index.html"
expect_out "demo package page shows its description" \
    "Demo greeting library" grep -F "Demo greeting library" "$TMP/site/packages/greeter.html"
check_file "site stylesheet generated" "$TMP/site/style.css"
check_file "site .nojekyll generated" "$TMP/site/.nojekyll"

# ---------- 12. a fresh project consumes the package from this index ----------
cd "$TMP"
"$XPM_BIN" new app >/dev/null
cd "$TMP/app"
export XPM_INDEX="$IDX"
expect_out "xpm add greeter from the Spore index" \
    "added greeter 0.1.0" "$XPM_BIN" add greeter
cat > src/main.xp <<'EOF'
~link "greeter"

pulse main() {
    beam greeter_hello("app")
}
EOF
expect_out "consumer runs the package from the index" \
    "Hello, app, from greeter!" "$XPM_BIN" run

# ---------- summary ----------
echo "----------------------------------------"
echo "spore e2e: $PASSN passed, $FAILN failed"
if [ $FAILN -eq 0 ]; then
    rm -rf "$TMP"
    exit 0
fi
echo "scratch kept for debugging: $TMP"
exit 1
