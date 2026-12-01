# openKylin rootfs

用 mmdebstrap 制作可导入 Docker 或 WSL 的 openKylin 用户空间。当前构建目标是 **Nile（2.0 系列）的 amd64 和 arm64**。每次构建一个原生架构。RISC-V、LoongArch 和其他发行版本尚未纳入构建矩阵。

## 构建

在与目标架构相同的 Ubuntu 24.04 主机上安装依赖。脚本使用宿主机已有的 APT 配置。临时环境和目标软件包由 mmdebstrap 管理。

```bash
sudo apt-get update
sudo apt-get install --no-install-recommends mmdebstrap gpgv ca-certificates curl python3
sudo ./build.sh --release nile --arch amd64 --profile standard
```

默认使用 Nile、宿主架构及 standard。arm64 主机可直接运行 `sudo ./build.sh`。`standard` 包含原清单中的系统管理和网络工具。`minimal` 仅在 minbase 上显式添加 APT、归档密钥、CA 证书、adduser 和中英文 locale。可在 macOS 或 Linux 用 `./build.sh --arch arm64 --profile minimal --print-config` 查看最终源与包清单。

默认输出在 `rootfs/<发行版>-<架构>-<profile>/`。每个目录包含 tar.gz、记录软件包名称 / 版本 / 架构的无表头 TSV 、CycloneDX SBOM 和三者的 SHA-256。可以用 `sudo env OUT_DIR=/绝对路径 ./build.sh` 指定其他位置。已有结果目录会使构建退出。Docker、Podman 与 WSL 在启动时提供 DNS；直接使用 chroot 时请自行配置其 /etc/resolv.conf。每次运行使用独立暂存目录，归档解包测试通过后才移入结果目录。

```bash
cd rootfs/nile-amd64-standard
sha256sum -c openkylin-rootfs-amd64.sha256
docker import openkylin-rootfs-amd64.tar.gz openkylin:nile
docker run --rm openkylin:nile /bin/sh -c 'cat /etc/os-release; dpkg --print-architecture'
```

## 软件源和信任链

构建只启用官方 HTTPS 归档的 `nile`、`nile-security`、`nile-updates`，组件为 `main cross pty`。两个架构的 Nile 索引都提供 standard 直接请求的包。`openkylin-archive-anything` 用于安装额外 PPA 配置和密钥，因此已从清单移除。默认配置也移除了 `nile-proposed` 和跨发行版的 Yangtze PPA。

构建使用随仓库保存的 Nile 官方公钥，每次复制到独立目录并校验 SHA-256。原始官方密钥包的 SHA-256 为 `20e08c2f2c713ff9edaf26522b0538debdce9ad4aff3b41444ba58426dab7f6c`。上游身份是 `openKylin Archive Signing Key <release-team@openkylin.top>`。公钥取自官方 keyring 包的 `/usr/share/keyrings/openkylin-archive-keyring.gpg`。其 SHA-256 为 `5743a461eaad03a40caddfb115d8dc77663e6565c2161c470dc5a94ea98df1f2`。Nile 自身已签名的软件包索引提供的 `2022.05.12-ok1` 与归档池中 `2022.05.12-ok3` 的该公钥文件逐字节一致。[官方 keyring 包目录](https://archive.openkylin.top/openkylin/pool/main/o/openkylin-keyring/)

每条源均以 `signed-by` 限定完整指纹 `09FFC10EA273DD29A986B1108B313CEAFF592D96`。宿主 APT 用已校验的公钥引导，镜像内的 APT 使用随发行版安装的 openkylin-keyring。验签、索引或依赖解析失败会终止构建。可独立复核归档签名：

```bash
keydir=$(mktemp -d)
scripts/fetch-keyring.sh "$keydir" || exit 1
for suite in nile nile-security nile-updates; do
  curl -fsSLo "$suite.InRelease" "https://archive.openkylin.top/openkylin/dists/$suite/InRelease" || exit 1
  gpgv --keyring "$keydir/archive.gpg" "$suite.InRelease" || exit 1
done
rm -rf -- "$keydir"
```

## 测试与发布

`tests/config.sh` 离线检查两种架构、两个 profile 和非法参数。`shellcheck build.sh config/hooks.chroot/second-stage scripts/*.sh tests/*.sh` 检查脚本，`actionlint` 检查工作流。每次真实构建都会重新解包归档，在 chroot 中运行 shell、dpkg 和 APT，检查系统身份、架构、locale、源配置、请求的软件包和依赖状态，并在解包副本中执行一次带验签的 apt-get update。

针对 master 的 PR 和推送会按构建相关路径触发原生 amd64 / arm64 runner 并行构建 standard 和 minimal。CI 还会校验 SHA-256，并将每份归档导入 Docker 启动容器，核对容器内架构和系统身份。手动触发也只构建并上传 Actions artifacts。发布需维护者单独推送与 `version.txt` 一致的 `v<版本>` 标签；仅该事件在所有稳定目标构建成功后取得发布写权限，校验并收齐两个架构的 standard、minimal 归档及 manifest 后创建 Release。普通 PR 和 master 推送不会创建 Release。

### Actions 调度与上游监控

`config/targets.json` 维护经过验证的目标和原生 runner。调度器在运行前用固定的 openKylin 公钥验证三个套件的 InRelease，检查 Origin、Suite、目标架构和每个组件的 Packages.gz 摘要。新增目标还需通过构建脚本与真实归档测试。

- 构建相关 PR、master 推送和版本标签运行完整矩阵。文档类 PR 只运行路径判定和汇总检查。手动触发可按发行版、架构和 profile 筛选。例如 `gh workflow run build-rootfs.yml -f release=nile -f arch=arm64 -f profile=minimal`。
- 每天 UTC 19:23（北京时间次日 03:23）检查上游。架构索引有变化时重建该架构的两个 profile。指纹涵盖构建与验收脚本、当前 profile 的包列表、runner 镜像和工具包版本、目标配置及签名索引摘要。只有同一仓库、同一分支的指定监控工作流成功结束且对应附件仍有效时才跳过；摘要一致的已有产物链接写入运行摘要。产物保留七天，到期后重新构建。监控构建结束时再次验签并核对指纹。发行版使用滚动软件源，指纹用于变更检测，不能证明字节级可复现。
- 使用 `-f incremental=true` 可手动执行同一流程。监控和手动运行只上传 Actions 产物。由 GitHub 在仓库默认分支运行定时任务，具体开始时间受排队影响。
- 解包副本实际安装、运行并卸载 tree，执行 APT 升级。稳定架构先从签名索引安装一个较旧的小包，再验证升级后的真实版本和 dpkg 状态。原始归档分别在 Docker 和 Podman 中离线启动。运行摘要记录阶段耗时、归档大小、包数、宿主内核。此处的内核版本指 runner 实际运行的内核。
- 构建或依赖下载出现已识别的网络错误时，最多额外重试一次。签名、哈希、包依赖及未识别错误直接报错。失败阶段日志可在对应的 diagnostics 附件查看。

其他仓库可在 job 级别复用 `.github/workflows/native.yml`。将下面的占位符换成托管该工作流的实际完整提交 SHA。运行使用被调用版本的构建脚本，产物上传到调用方本次运行，无需传入组织令牌。

```yaml
jobs:
  rootfs:
    permissions:
      contents: read
      actions: read
    uses: LinuxKernelBuilder/openkylin-rootfs/.github/workflows/native.yml@<完整提交SHA>
    with:
      release: nile
      arch: arm64
      profile: minimal
```

### 发布、实验与维护

每个新版归档附带 `.cdx.json`，列出 DPKG 记录的软件包、版本、架构及归档 SHA-256。正式标签先签发 GitHub/Sigstore 来源证明，再验证证明并向 GHCR 推送 standard 和 minimal 的双架构 OCI 镜像。PR 和稳定标签使用本次运行的 minimal 候选归档执行 WSL2、双架构 QEMU 和 macOS 读取检查；正式发布等待这些检查通过。每周独立复测使用当时的稳定版。稳定版可用 `gh attestation verify <文件> --repo LinuxKernelBuilder/openkylin-rootfs` 验证；v1.2.0 早于这项功能。镜像标签分别为 `ghcr.io/linuxkernelbuilder/openkylin-rootfs:v<版本>` 和 `v<版本>-minimal`。每日候选通道使用 Actions 的 `nightly-index` 附件，记录本次新建或复用的已测归档链接及其指纹。

| 工作流 | 运行方式及证据 |
|---|---|
| Upstream catalogue | 每两小时发现上游发行代号并尝试验签，比较主源、南京大学镜像和构建归档入口的签名元数据。校验 Packages 压缩文件摘要后记录请求包的版本、依赖和前次差异。发现新版不会自动启用。 |
| Scan stable package inventory | 每六小时扫描稳定版包清单，缓存扫描数据库并上传 Grype JSON。openKylin 公告覆盖率未知，扫描匹配条数只能作为排查线索。 |
| Stable compatibility lab | 每周使用 QEMU 全系统模式实际启动 Ubuntu generic 内核和 openKylin initramfs；Windows 实际尝试 WSL2 导入并报告宿主能力；macOS 检查哈希并读取归档内系统标识。 |
| Independent reproducibility comparison | 每周在两台独立 runner 上构建 amd64 minimal，对照签名输入、工具版本、软件包、归档摘要和文件元数据。差异会保存在附件中，并使检查失败。 |
| Experimental foreign bootstrap | 每月检测宿主对 riscv64 / loong64 的 binfmt 支持；具备解释器时实际 bootstrap、解包并运行客体测试。实验产物仅保留三天，独立于稳定版。 |
| Builder image | 原生构建带 mmdebstrap 的 OCI 工具环境，使用 BuildKit 缓存，每月强制刷新 APT 层。镜像以运行 ID、源码提交和架构区分，摘要记入运行摘要。 |
| Build Center | GitHub Pages 展示正式下载、清单、SBOM、最近工作流状态和耗时；JSON 可直接下载。 |
| Build incidents / Storage retention report | 默认分支的失败按事件归并 Issue。每月统计附件和缓存的字节数及到期时间。Actions 按附件保留期自动清理，正式 Release 独立保存。 |

稳定版可选用 GitHub App 通知同组织下游。在本仓库配置 `DOWNSTREAM_APP_ID`、`DOWNSTREAM_REPOSITORIES`（仓库短名 JSON 数组）以及 `DOWNSTREAM_APP_PRIVATE_KEY` secret，并把 App 仅安装在目标仓库。接收事件 `openkylin-rootfs-published`，按 `client_payload.delivery_id` 去重。请求本仓库构建则使用不同的 `rootfs-build-request` 事件，可传 release、arch、profile，无发布权限。默认无下游名单。


### 镜像发布验收

版本标签须指向 master 合并历史中的提交，并匹配 version.txt。PR 在两种原生 runner 的临时镜像仓库中验证确定性 OCI 索引、重复推送、摘要冲突和匿名启动。正式标签使用相同的发布脚本，为归档、SBOM 和两个 OCI 索引签发来源证明。两个架构分别匿名拉取并启动镜像后，发布作业在草稿中核齐 16 个附件，公开后匿名下载并再次验证。重跑会核对已有摘要，补传草稿缺失的附件，遇到冲突立即停止。首次发布要求 GHCR 包可公开拉取。

软件源监控独立记录每个入口的验签结果和响应时间，失败时保留报告。原生构建首次使用官方主源。在已识别的网络故障重试时，只有备用入口的基础、安全和更新套件均通过签名、身份、架构以及索引摘要核对才使用该入口。构建结束时再次核对，归档内保留主源。初始调度仍需要能取得主源的签名元数据。

增量运行记录归档复用数和目标总数。每次构建尝试记录持续时间及 runner 非回环网络接口的接收字节变化，包含同一时段的后台流量。当前未启用跨任务 DEB 包缓存。

备用下载地址取自 [openKylin 社区镜像名单](https://www.openkylin.top/downloads/mirrors-cn.html)。PR 和正式版本标签也执行 amd64 minimal 独立双机构建，差异会阻止质量检查通过。
