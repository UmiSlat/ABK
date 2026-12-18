# HyperOS 4 存储能力移植补丁（小米内核能力移植）

状态：**实验性归档分支** `feat/os4-storage-parity`（从 ABK 上游 `dev` 基线 `32609814` 新开）。
本目录只保存小米 HyperOS 4 原厂存储能力移植到 ACK 的补丁集及说明，**尚未接入 ABK 2.0.0 的 `build.yml` / root-provider / 模块编排流程**，也不是可直接刷机的包。

## 基线与对象

- 移植基线：ACK `android15-6.6` / `339c7c85511e9c6df8d67e7e06ff111a246a40b8`（6.6.118）
- 对象：haotian（小米 15 Pro）与 piano（小米平板）共用的 OS4 原厂 Image
- 原厂 Image SHA-256：`7c9ecc459dde9a87c1fd9d8c0227cee1957ac8cde7f9d6cbe9aba4a3cbf6f91d`
- 补丁来源：`ABK-OS4-storage-parity-v3.zip` 的 0001-0006 与 `hybrid-work` 的 0008/0009；0007 为旧 `v3test2` 测试包使用的 test-only 旁路

## 应用顺序

```bash
cd <ACK android15-6.6 内核树>
git apply --check .github/patches/os4-storage-parity/0001-erofs-lz4-oem-parity.patch
git apply .github/patches/os4-storage-parity/0001-erofs-lz4-oem-parity.patch
git apply .github/patches/os4-storage-parity/0002-f2fs-vip-oem.patch
git apply .github/patches/os4-storage-parity/0003-scsi-bounded-batch-unmap.patch
git apply .github/patches/os4-storage-parity/0004-f2fs-oem-layout-hybrid-contract.patch
git apply .github/patches/os4-storage-parity/0005-f2fs-vip-reload-fix.patch
git apply .github/patches/os4-storage-parity/0006-f2fs-hybrid-geometry-fix.patch
git apply .github/patches/os4-storage-parity/0008-f2fs-hybrid-allocator-gc.patch
git apply .github/patches/os4-storage-parity/0009-sd-dm-hybrid-query.patch
```

- 正式顺序固定为：`0001`-`0006` → `0008` → `0009`。`0004` 假设 `0002`/`0003` 已应用，`0005`/`0006` 假设 `0004` 已应用；`0008` 依赖 `0001`-`0006`，`0009` 在 `0008` 之后。
- `0007-test-only-hybrid-bypass.patch` **仅用于不应用 `0008` 时的旧版 `0001`-`0006` 一次性 loop 镜像测试**：与 `0008` 双向互斥（`0008` 重写了 `fs/f2fs/hybrid.c` 第 16–90 行并已自带 `f2fs.hybrid_experimental=1` 显式旁路），因此带 `0008` 测试时直接走 `0001`-`0006` → `0008` → `0009`，不要叠用 `0007`；它让 `hybrid_experimental=1` 时绕过 OEM UFS/块层能力查询；**不要带进正式包或真实 `/data` 环境**。原始 `.105` 测试补丁的 hunk 头多算了一行导致 `git apply` 报 corrupt patch，本分支已修正 hunk 头（补丁内容未变），`git apply --check` 通过。
- 若目标树已经包含其中某项（例如某些设备基线已带 EROFS OEM v2），跳过对应补丁，不要重复应用。若上下文有差异，先 `git apply --check`，必要时用 `git apply --3way`，并保留冲突处的原厂字段/函数。

## 文件

| 文件 | 说明 | SHA-256 |
|---|---|---|
| `0001-erofs-lz4-oem-parity.patch` | EROFS LZ4 就地解压余量 OEM v2：`lz4asm.support=1` 时 `(inputsize>>8)+65`，否则 32；含裸参数 `str==NULL` 保护与 `implace` 日志 | `4a8d81a45c26b6e3ccbdcc516bae47072beb006ecdddd1f2d41a7ffb0da6951a` |
| `0002-f2fs-vip-oem.patch` | F2FS VIP 重建：独立 ioctl #200、`FI_VIP_FILE` bit 38、48 字节管理器（sorted/unsorted、FIFO、count/capacity 1000/2000、enabled）、容量 ≤30GiB 禁用、`vip_file_enable` 默认 0、读 BIO 设 `IOPRIO_CLASS_RT` | `95fd6d16a730950dede24498d15d798f46fe99f56c225fd0f3c8a03b9ac8433e` |
| `0003-scsi-bounded-batch-unmap.patch` | 通用 per-bio 批量 UNMAP：`CONFIG_SCSI_BATCH_UNMAP`，按 bio 编码 descriptor，遵守 VPD `max_unmap_descriptors`、单页 payload、16-bit 长度与队列上限 | `794a3f324966e7bbb00587758c81400ca0e73756857a1bfc255fc37477c72e65` |
| `0004-f2fs-oem-layout-hybrid-contract.patch` | OEM 私有布局与 Hybrid 契约：`f2fs_mount_info` 尾部字段、`f2fs_sb_info.hi`（4728，192B）、`alloc_range`/`gc_control.dir` 等；`hybrid=%u` 选项/sysfs；`f2fs_hw_support_hybrid()` 查询；`f2fs_get_alloc_range()`、`f2fs_set_inode_dst_flag()` | `a6c76a6137470c2e6a97e0cd1aa38f3a2624c7ea287aec90e4faecdc2d085dd7` |
| `0005-f2fs-vip-reload-fix.patch` | VIP 关闭 → inode 重载 → 再开启的读优先级修复：`iget` 恢复 `FI_VIP_FILE`、`f2fs_is_vip_file()` 直接查注册表；相对 OEM 的主动修正 | `8fec7809c7287af1ff7a9e44b401bb8e9024ed1faf4b0f551afb18802b442852` |
| `0006-f2fs-hybrid-geometry-fix.patch` | Hybrid 诊断模式几何修复：允许无 `sbi->devs` 的单设备非 zoned；`s_ndevs > 1` 才拒绝；修复 `start_segno` 无符号下溢；边界校验 | `a16d92b17a86e3f5bd123348b1cac75160297c7dbd8a84ee6086519bbdb6aee4` |
| `0007-test-only-hybrid-bypass.patch` | **仅测试**：`hybrid_experimental=1` 时 `f2fs_hw_support_hybrid()` 直接返回 true（已修正 hunk 头） | `a2da3e7adfb0909ec22905fdc4f0db11622b55165af2997e459d231608115537` |
| `0008-f2fs-hybrid-allocator-gc.patch` | Hybrid 分配器/GC：4 个 ext cursor（HOT/WARM/COLD，pinned 固定 MAIN）、范围 LFS、checkpoint 8..11、`MAIN2EXT`/`EXT2MAIN`、写满 fallback、GC cached victim 过滤、回滚与 config-off 保护、section/zoned/pinned 限制；v8.1 修复未使用的 ext pinned 游标初始化 | `76a9f592d2134c483815be552b300bc37b7dfe52e4757b383c5086e2b3d3beb1` |
| `0009-sd-dm-hybrid-query.patch` | `QUEUE_FLAG_HYBRID`（`blkdev.h`）、`sd` probe 设置、`dm-table` 复制到 dm queue、f2fs queue flag 查询 | `9bfc55200ac3870ed6c8a1ea025dac5f95d3c23aee8bc71ef19abb691e68a4cc` |
| `config-fragment.config` | 必需配置片段及布局约束 | `ddf1b1f5aa09d40cea207966b5f97eb50ea5aedcea362e9ac5f3a6b96559edd1` |
| `layout-verification.json` / `verify-layout.sh` | parity v3 的 BTF 布局对照与 `pahole -F btf` 校验脚本 | 见文件 |
| `build-evidence.txt` | parity v3 的本地编译验证记录 | 见文件 |

## 配置注意事项

- `CONFIG_F2FS_VIP_FILE=y`、`CONFIG_F2FS_FS_HYBRID_UFS=y`、`CONFIG_SCSI_BATCH_UNMAP=y`。
- `CONFIG_F2FS_FS_HYBRID_UFS` 是**布局/契约**开关，不等于启用 Hybrid 分配；不启用 `hybrid=` 时普通 F2FS 行为不变。
- 布局对齐要求（见 `config-fragment.config`）：`CONFIG_F2FS_FS=y`、`CONFIG_F2FS_STAT_FS=y`、`CONFIG_F2FS_IOSTAT=y`、`CONFIG_F2FS_FS_COMPRESSION=y`、`CONFIG_F2FS_FS_XATTR=y`、`CONFIG_F2FS_FS_POSIX_ACL=y`、`CONFIG_QUOTA=y`、`CONFIG_FS_VERITY=y`；并保持 `CONFIG_F2FS_FAULT_INJECTION` 关闭，否则 `f2fs_mount_info` 布局（`ext_start` 在 372）会偏移。

## 已验证的范围

- **补丁重放检查（2026-12-17）**：在干净 ACK `339c7c855` 临时索引上按 `0001`-`0006` → `0008` → `0009` 顺序逐条 `git apply --cached` 验证通过；`0001`-`0006` → `0007` 测试顺序也通过（`0007` 与 `0008` 双向互斥，见上）。
- **parity v3（0001-0006）**：在干净 `339c7c855` 上逐条 `git apply --check` 通过；本地 ACK 编译通过；`verify-layout.sh` 15 项全部 `OK`（历史 Image 校验记录见包内 `build-evidence.txt`，不要用原包 README/MANIFEST 中相互不一致的 Image SHA 作为判定值）。
- **设备验证（2026-11-30，haotian / 旧 v3test2）**：0002 VIP ioctl 注册/注销成功、`vip_file_enable=1`；0005 关闭/重载/再开启后 `block_rq_issue` 从 `be` 变 `rt`；0006 在 512MB loop 上合法 `hybrid=0x2000` 挂载成功、越界/不对齐返回 `-EINVAL`。
- **v8 / v8.1（0001-0006 + 0008 + 0009）**：
  - v8 故障注入：512MB loop 的 ext 最后一块（块 `130559`）注入 `FAULT_NO_SEGMENT`，回滚日志连续出现；`fsck.f2fs -f` 全 `[Ok..]`；普通 F2FS 挂载读取 267 个文件 md5 全部 OK。
  - v8.1 修复 ext pinned 游标初始化问题（ext free=1 时 `hybrid` 挂载失败）；v8.1-fi 实测 ext free=1 时重挂成功，267 文件 md5 OK，fsck 后再次重挂仍 OK。
  - 产物：haotian 生产候选 `AK3-haotian-ab10002407-hybrid-alloc-v81-20261206.zip`（AK3 `3bdaa708…`，Image `eb9cf5bb…`，build ID `59e3e3d5…`）；FI `51db8691…` / Image `d4d96667…` / build ID `0c42fe5a…`；无内置 ntsync Image `96f5c1e9…` / build ID `2aee7008…`（piano 用该 Image 装入 run37 AK3，AK3 `b5db76dd…`）。
  - 导出符号 9,127，0 缺失、0 CRC 不匹配；Hybrid 开/关与 `CONFIG_F2FS_STAT_FS=n` 均构建通过。

## 限制与风险

1. **真实 `/data` 未启用 Hybrid**：目前只在一次性 loop 镜像上验证；原厂 haotian 的 `fstab.qcom` 也没有 `hybrid=`。不要给 `/data` 加 `hybrid=`。
2. **Hybrid 范围限制**：多段 section 仍拒绝；zoned/多设备拒绝；pinned 固定 MAIN。压缩簇失败路径、pinned 物理连续性、`checkpoint=disable` 下回滚记账尚未实测。
3. **未接线的 OEM 私有策略**：`dst_flag` 尚未被分配器消费；`task_flag` 依赖的原厂 vendor hook 在 ACK 不存在；`cold_perm_exts`、`undiscard_small/middle/large_blks` 未接线；`f2fs_stat_info` 12 组游标统计未展开；`hybrid_*` 阈值默认 0（与原厂一样依赖运行时 sysfs 设置，未还原用户态策略值）。
4. **FastDiscard 不移植**：`0003` 是通用 per-bio 批量 UNMAP，不是原厂私有 `xiaomi_fastdiscard_info` gate/对象/统计。haotian VPD `max_discard_segments=16` 可批量；piano VPD `max_unmap_descriptors=1` 回退单 range（无批量收益，不是缺陷）。
5. **相对 OEM 的主动差异**：`0005` 使 VIP 读路径按注册表优先于 inode flag；VIP 注册/注销加了 `CAP_SYS_NICE` 检查。严格 OEM 行为可跳过 `0005` 并评估权限检查。
6. **EROFS 两套方案不要混用**：这里的 `0001` 是 OEM v2（`lz4asm.support` gated，保留手机 dmesg 文案）；公共/上游修复已统一为无条件 `(srcsize>>8)+65`，见 ABK / WildKernel 的 `fix/erofs-lz4-inplace-margin` 分支。若要合入 ABK 2.0.0 主流程，应改用核心构建步骤，不要在应用 `0001` 后再叠加无条件脚本。
7. **未接入当前分支的 CI/工作流**：本分支只是补丁归档；补丁未作为 `root-provider` 或 `build-modules` 接入 ABK 2.0.0，尚未在 2.0.0 上重新做完整构建/设备验收。应用到其他 ACK 基线时需重新核对补丁上下文与导出 CRC。
