#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
dest=${1:?Usage: patch_selinux_decompiler.sh DECOMPILER_DIRECTORY}
patch="$root/patches/selinux-legacy-partitions.patch"
if git -C "$dest" apply --reverse --check "$patch" 2>/dev/null; then
  echo 'SELinux legacy compatibility patch already applied.'
elif git -C "$dest" apply --check "$patch"; then
  git -C "$dest" apply "$patch"
  echo 'Applied SELinux legacy flags and optional-partition compatibility patch.'
else
  echo '::error::SELinux decompiler changed; compatibility patch needs review.' >&2
  exit 1
fi
