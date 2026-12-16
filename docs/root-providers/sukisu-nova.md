# SukiSU-Nova Root provider（实验性）

`root-providers/sukisu-nova/` 是 ABK 2.0.0 `root-providers` 体系下的实验性 Root 实现，从上游 `dev` 基线 `32609814` 新开在实验分支 `feat/sukisu-nova` 上，未合入 `dev`。

## 固定版本

| 项 | 值 |
|---|---|
| 源码仓库 | `SukiSU-Nova/SukiSU-Nova` |
| 固定提交 | `c60f21b9e00e35e898f8d21e0612465b76b9beec`（tag `v3.0.0`，`main` 系） |
| 内核版本号 | `KSU_VERSION=35000`、`VERSION_TAG=3.0.0`（补丁包固定，不随上游 `main` 推导） |
| 配套管理器 | `SukiSU_Nova_v3.0.0_35000-arm64-v8a-release.apk`，SHA-256 `1202adb835a64d8b3df703da7884a2966f8728c131cffb29fb5f48d31d81ac85` |
| ABK Control | `depends=abk_control`，`abkControlAdapter=identity` |

`patchpack.json` 复用 SukiSU provider 的管理器兼容补丁（识别原版 Nova 管理器 `com.sukisu.nova` 与 ABK Release 管理器 `com.abk.kernel`），并针对 Nova v3.0.0 的 `manager/apk_sign.h`、`manager/throne_tracker.c`、`kernel/Kbuild` 做了适配。

## 限制

1. **暂不支持 SUSFS。** 当前钉住的是 `main` 系的 `v3.0.0`（`c60f21b9`），不是 `builtin` 分支（`4bec532d` / `builtin-new`），没有内置 SUSFS 钩子。`build.yml` 在 `ksu_variant=SukiSU-Nova` 且 `enable_susfs=true` 时会直接报错并终止；GKI 工作流默认传入 `enable_susfs: false`，默认路径不受影响。旧实验分支 `Sun20070503/ABK` 的 `diag/haotian-lto` 曾用 `builtin` 分支 `4bec532d` 跑通 Nova + SUSFS，但尚未迁入本 provider。
2. **暂不支持 KPM。** KPM 的 Kconfig 注入、补丁和显示条件目前仍只覆盖 `SukiSU` / `BakaSU`；`use_kpm=true` 时会直接报错提示关闭 KPM。
3. **升级需要手工同步。** 更换 Nova 版本时，需要同时更新 `root-providers/sukisu-nova/module.prop` 的 `rootCommit`、`patchpack.json` 的适配锚点、`build.yml` 中的管理器和版本常量，并在真实源码上重跑 provider 补丁编排。当前 provider 只从 `main` 分支检出单个固定 commit，不能在构建时自动切换 `main` / `builtin` 两个分支。
4. **验证范围有限。** 已验证：`.github/tests`（`54 passed / 6 skipped`）和本地 `prepare-nyasu-build.py` 的真实 Nova 源码编排（provider 26 步 + ABK Control 2 步全部应用，生成 `abk_control` 文件、注入 supercall 桥接并链接 `drivers/kernelsu`）。尚未在本分支实际完成一次完整内核编译、产物比对或设备刷机验证；ABK Control 与 ABK Release 管理器在 Nova 上的运行时桥接也尚未做设备实测。
5. **版本漂移风险。** Nova 上游 `main` 持续更新；当前只保证固定 commit 的补丁上下文。若强制使用不存在于 `main` 的 commit，`checkout_provider` 固定 `--branch main` 的检出会失败。
6. **旧管理器下载入口不适用。** `main.yml` / 单内核工作流中的旧 `get-manager`、`get-ksu-manager` 已对 `SukiSU-Nova` 跳过；配套管理器改由 `build.yml` 下载、校验并上传 `SukiSU-Nova-manager-arm64` artifact。
