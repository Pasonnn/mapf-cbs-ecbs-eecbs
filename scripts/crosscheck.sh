#!/usr/bin/env bash
# Cross-check our solvers against the reference EECBS implementation.
#
#   scripts/crosscheck.sh [extra arguments for scripts/crosscheck.py]
#
# Clones github.com/Jiaoyang-Li/EECBS at a pinned commit into third_party_check/
# (git-ignored, outside src/), builds it, then runs scripts/crosscheck.py, which
# solves the same instances with both implementations and compares the results.
# The reference code is only executed as an external program for comparing numbers;
# none of it is copied into this repository.
#
# Requirements: git, cmake, a C++ compiler, and Boost (program_options, system,
# filesystem), e.g. on Ubuntu:
#   sudo apt-get install -y libboost-program-options-dev libboost-system-dev \
#     libboost-filesystem-dev
set -euo pipefail

EECBS_URL="https://github.com/Jiaoyang-Li/EECBS.git"
EECBS_COMMIT="06ec70585dc4ad73177580a4ef91138335fd4d24"

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
check_dir="$repo_root/third_party_check/EECBS"

if [ ! -d "$check_dir/.git" ]; then
  git clone --quiet "$EECBS_URL" "$check_dir"
fi
git -C "$check_dir" fetch --quiet origin "$EECBS_COMMIT" 2>/dev/null || true
git -C "$check_dir" checkout --quiet "$EECBS_COMMIT"

if [ ! -x "$check_dir/build/eecbs" ]; then
  echo "Building reference EECBS at ${EECBS_COMMIT:0:7}"
  if ! cmake -S "$check_dir" -B "$check_dir/build" -DCMAKE_BUILD_TYPE=Release \
      > "$check_dir/cmake.log" 2>&1; then
    echo "error: CMake configure failed; is Boost installed? See $check_dir/cmake.log" >&2
    exit 1
  fi
  cmake --build "$check_dir/build" -j > "$check_dir/build.log" 2>&1 || {
    echo "error: build failed, see $check_dir/build.log" >&2
    exit 1
  }
fi

cd "$repo_root"
exec uv run python scripts/crosscheck.py --eecbs "$check_dir/build/eecbs" "$@"
