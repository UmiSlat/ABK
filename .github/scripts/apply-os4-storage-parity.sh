#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "usage: $0 <common-kernel-root>" >&2
  exit 2
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
patch_dir="$script_dir/../patches/os4-storage-parity"
expected_base="${OS4_STORAGE_EXPECTED_BASE:-}"

# Match the custom-option step's last-assignment-wins behavior, including
# explicit "is not set" lines. Never evaluate configuration text as shell code.
config_enabled() {
  local symbol=$1 line enabled=0
  while IFS= read -r line || [ -n "$line" ]; do
    line=${line//$'\r'/}
    if [[ "$line" =~ ^[[:space:]]*${symbol}=(.*)$ ]]; then
      if [[ "${BASH_REMATCH[1]}" =~ ^[[:space:]]*[yY][[:space:]]*$ ]]; then
        enabled=1
      else
        enabled=0
      fi
    elif [[ "$line" =~ ^[[:space:]]*#[[:space:]]*${symbol}[[:space:]]+is[[:space:]]+not[[:space:]]+set[[:space:]]*$ ]]; then
      enabled=0
    fi
  done <<< "${CUSTOM_KERNEL_OPTIONS:-}"
  [ "$enabled" -eq 1 ]
}

shopt -s nocasematch
selected=0
for sym in CONFIG_F2FS_VIP_FILE CONFIG_F2FS_FS_HYBRID_UFS CONFIG_SCSI_BATCH_UNMAP; do
  if config_enabled "$sym"; then
    selected=1
    break
  fi
done

if [ "$selected" -eq 0 ]; then
  echo "No OS4 storage parity option selected."
  exit 0
fi

for forbidden in CONFIG_F2FS_CHECK_FS CONFIG_F2FS_FAULT_INJECTION; do
  if config_enabled "$forbidden"; then
    echo "::error::OS4 storage parity requires ${forbidden} to remain disabled (f2fs_mount_info layout)." >&2
    exit 1
  fi
done

# Formal series order: 0002-0006 -> 0008 -> 0009.
# Deliberately skip 0001 (handled globally by patch-erofs-lz4-margin.py) and
# 0007 (test-only loop-image bypass).
patches=(
  "$patch_dir/0002-f2fs-vip-oem.patch"
  "$patch_dir/0003-scsi-bounded-batch-unmap.patch"
  "$patch_dir/0004-f2fs-oem-layout-hybrid-contract.patch"
  "$patch_dir/0005-f2fs-vip-reload-fix.patch"
  "$patch_dir/0006-f2fs-hybrid-geometry-fix.patch"
  "$patch_dir/0008-f2fs-hybrid-allocator-gc.patch"
  "$patch_dir/0009-sd-dm-hybrid-query.patch"
)
hashes=(
  "95fd6d16a730950dede24498d15d798f46fe99f56c225fd0f3c8a03b9ac8433e"
  "794a3f324966e7bbb00587758c81400ca0e73756857a1bfc255fc37477c72e65"
  "a6c76a6137470c2e6a97e0cd1aa38f3a2624c7ea287aec90e4faecdc2d085dd7"
  "8fec7809c7287af1ff7a9e44b401bb8e9024ed1faf4b0f551afb18802b442852"
  "a16d92b17a86e3f5bd123348b1cac75160297c7dbd8a84ee6086519bbdb6aee4"
  "76a9f592d2134c483815be552b300bc37b7dfe52e4757b383c5086e2b3d3beb1"
  "9bfc55200ac3870ed6c8a1ea025dac5f95d3c23aee8bc71ef19abb691e68a4cc"
)

common_root=$(cd -- "$1" && pwd -P)
git_root=$(git -C "$common_root" rev-parse --show-toplevel)
if [ "$git_root" != "$common_root" ]; then
  echo "::error::The common kernel path must be its Git repository root." >&2
  exit 1
fi
actual_base=$(git -C "$common_root" rev-parse --verify 'HEAD^{commit}')
if [ -n "$expected_base" ]; then
  if ! git -C "$common_root" merge-base --is-ancestor "$expected_base" "$actual_base" 2>/dev/null; then
    echo "::error::OS4 storage parity patches require common HEAD ($actual_base) to descend from $expected_base." >&2
    exit 1
  fi
else
  makefile="$common_root/Makefile"
  if [ ! -f "$makefile" ]; then
    echo "::error::OS4 storage parity patches require a Linux 6.6 common kernel tree (missing Makefile)." >&2
    exit 1
  fi
  k_ver=$(sed -n 's/^VERSION[[:space:]]*=[[:space:]]*\([0-9][0-9]*\).*/\1/p' "$makefile" | head -n 1)
  k_patchlevel=$(sed -n 's/^PATCHLEVEL[[:space:]]*=[[:space:]]*\([0-9][0-9]*\).*/\1/p' "$makefile" | head -n 1)
  if [ "$k_ver" != "6" ] || [ "$k_patchlevel" != "6" ]; then
    echo "::error::OS4 storage parity patches require a Linux 6.6 common kernel tree (got ${k_ver:-unknown}.${k_patchlevel:-unknown})." >&2
    exit 1
  fi
fi

for i in "${!patches[@]}"; do
  patch=${patches[$i]}
  if [ ! -f "$patch" ]; then
    echo "::error::Missing OS4 storage parity patch: $patch" >&2
    exit 1
  fi
  actual_hash=$(sha256sum -- "$patch")
  actual_hash=${actual_hash%% *}
  if [ "$actual_hash" != "${hashes[$i]}" ]; then
    echo "::error::OS4 storage parity patch SHA256 mismatch: $patch" >&2
    exit 1
  fi
done

# Validate and apply sequentially in strict mode (no fuzz, no rejects).
# Because later patches build on earlier ones (0004->0002/0003, 0005/0006->0004,
# 0008->0001-0006, 0009->0008), check them together on a temporary index first.
tmp_index=$(mktemp)
trap 'rm -f "$tmp_index"' EXIT
index_path=$(git -C "$common_root" rev-parse --git-path index)
case "$index_path" in
  /*) ;;
  *) index_path="$common_root/$index_path" ;;
esac
cp "$index_path" "$tmp_index"
GIT_INDEX_FILE="$tmp_index" git -C "$common_root" add -u
for patch in "${patches[@]}"; do
  GIT_INDEX_FILE="$tmp_index" git -C "$common_root" apply --cached -- "$patch"
done
for patch in "${patches[@]}"; do
  git -C "$common_root" apply -- "$patch"
done

printf 'Applied OS4 storage parity patches (0002-0006, 0008-0009) at common HEAD %s:\n' "$actual_base"
printf '  %s\n' "${patches[@]}"
