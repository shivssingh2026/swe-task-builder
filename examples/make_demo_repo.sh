#!/bin/bash
# Build a tiny demo repository with a real bug and a fix commit, for trying swebuild.
#   bash examples/make_demo_repo.sh /tmp/tinydur
# Tags: v0.1 (initial), bug (base commit), fix (fix + tests), bad-fix (fix that breaks a test),
#       untested-fix (fix without tests).
set -euo pipefail
R=${1:-/tmp/tinydur}
rm -rf "$R" && mkdir -p "$R/tinydur" "$R/tests" && cd "$R"
git init -q -b main
git config user.name "Demo Author" && git config user.email "demo@example.com"
commit() { GIT_AUTHOR_DATE="$1" GIT_COMMITTER_DATE="$1" git commit -q -m "$2"; }

cat > tinydur/__init__.py <<'PY'
from .duration import parse_duration

__all__ = ["parse_duration"]
PY
cat > tinydur/duration.py <<'PY'
"""Parse durations like '90s' or '2h' into seconds."""
import re

UNITS = {"s": 1, "h": 3600}


def parse_duration(text: str) -> int:
    m = re.fullmatch(r"(\d+)([sh])", text.strip())
    if not m:
        raise ValueError(f"bad duration: {text!r}")
    return int(m.group(1)) * UNITS[m.group(2)]
PY
cat > tests/test_duration.py <<'PY'
import pytest

from tinydur import parse_duration


def test_seconds():
    assert parse_duration("90s") == 90


def test_hours():
    assert parse_duration("2h") == 7200


def test_rejects_garbage():
    with pytest.raises(ValueError):
        parse_duration("soon")
PY
git add -A && commit "2026-03-01T10:00:00Z" "Initial duration parser" && git tag v0.1

cat > tinydur/duration.py <<'PY'
"""Parse durations like '90s', '15m', '2h' or '1h30m' into seconds."""
import re

UNITS = {"s": 1, "m": 1, "h": 3600}
PART = re.compile(r"(\d+)([smh])")


def parse_duration(text: str) -> int:
    text = text.strip()
    if not text or PART.sub("", text):
        raise ValueError(f"bad duration: {text!r}")
    return sum(int(n) * UNITS[u] for n, u in PART.findall(text))
PY
git add -A && commit "2026-03-04T10:00:00Z" "Support minutes and combined units" && git tag bug

git checkout -q -b fix-branch
sed -i 's/"m": 1,/"m": 60,/' tinydur/duration.py
cat >> tests/test_duration.py <<'PY'


def test_minutes():
    assert parse_duration("15m") == 900


def test_combined_units():
    assert parse_duration("1h30m") == 5400
PY
git add -A && commit "2026-03-06T10:00:00Z" "Fix minute multiplier (15m parsed as 15 seconds)" && git tag fix

git checkout -q bug && git checkout -q -b bad-branch
sed -i 's/"m": 1,/"m": 60,/; s/"s": 1,/"s": 0,/' tinydur/duration.py
cat >> tests/test_duration.py <<'PY'


def test_minutes():
    assert parse_duration("15m") == 900
PY
git add -A && commit "2026-03-06T11:00:00Z" "Fix minutes (but break seconds)" && git tag bad-fix

git checkout -q bug && git checkout -q -b untested-branch
sed -i 's/"m": 1,/"m": 60,/' tinydur/duration.py
git add -A && commit "2026-03-06T12:00:00Z" "Fix minutes without tests" && git tag untested-fix
git checkout -q main
echo "demo repo ready at $R"
