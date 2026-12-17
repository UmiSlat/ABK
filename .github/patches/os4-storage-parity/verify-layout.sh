#!/bin/bash
# Usage: ./verify-layout.sh <vmlinux>
# Requires pahole with BTF support.
set -e
V=${1:?usage: verify-layout.sh <vmlinux>}
fail=0
check() {
    local type=$1
    local pattern=$2
    if pahole -F btf -C "$type" "$V" 2>/dev/null | grep -qE "$pattern"; then
        echo "OK   $type  $pattern"
    else
        echo "FAIL $type  $pattern"
        fail=1
    fi
}
check f2fs_sb_info        'size: 4920'
check f2fs_sb_info        'f2fs_hybrid_info.*hi;.*4728'
check f2fs_mount_info     'size: 512'
check f2fs_mount_info     'ext_start;.*372'
check f2fs_inode_info     'size: 1480'
check f2fs_inode_info     'dst_flag;.*1472'
check f2fs_io_info        'size: 128'
check f2fs_io_info        'alloc_range;.*120'
check discard_cmd_control 'size: 8424'
check f2fs_nm_info        'size: 424'
check f2fs_nm_info        'f2fs_vip_manager.*vip;.*376'
check victim_sel_policy   'alloc_range;.*68'
check f2fs_gc_control     'dir;.*64'
check f2fs_hybrid_info    'size: 192'
check f2fs_die_info       'size: 72'
exit "$fail"
