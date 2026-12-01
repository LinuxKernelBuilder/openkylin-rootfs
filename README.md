# openKylin rootfs

用 mmdebstrap 制作可导入 Docker 或 WSL 的 openKylin 用户空间。当前构建目标是 **Nile（2.0 系列）的 amd64 和 arm64**。每次构建一个原生架构。RISC-V、LoongArch 和其他发行版本尚未纳入构建矩阵。

## 构建

在与目标架构相同的 Ubuntu 24.04 主机上安装依赖。脚本使用宿主机已有的 APT 配置。临时环境和目标软件包由 mmdebstrap 管理。

```bash
sudo apt-get update
sudo apt-get install --no-install-recommends mmdebstrap gpgv ca-certificates curl
sudo ./build.sh --release nile --arch amd64 --profile standard
```

默认使用 Nile、宿主架构及 standard。arm64 主机可直接运行 `sudo ./build.sh`。`standard` 包含原清单中的系统管理和网络工具。`minimal` 仅在 minbase 上显式添加 APT、归档密钥、CA 证书、adduser 和中英文 locale。可在 macOS 或 Linux 用 `./build.sh --arch arm64 --profile minimal --print-config` 查看最终源与包清单。

默认输出在 `rootfs/<发行版>-<架构>-<profile>/`。每个目录包含 tar.gz、记录软件包名称 / 版本 / 架构的无表头 TSV 和两者的 SHA-256。可以用 `sudo env OUT_DIR=/绝对路径 ./build.sh` 指定其他位置。已有结果目录会使构建退出。每次运行使用独立暂存目录，归档解包测试通过后才移入结果目录。

```bash
cd rootfs/nile-amd64-standard
sha256sum -c openkylin-rootfs-amd64.sha256
docker import openkylin-rootfs-amd64.tar.gz openkylin:nile
docker run --rm openkylin:nile /bin/sh -c 'cat /etc/os-release; dpkg --print-architecture'
```

## 软件源和信任链

构建只启用官方 HTTPS 归档的 `nile`、`nile-security`、`nile-updates`，组件为 `main cross pty`。两个架构的 Nile 索引都提供 standard 直接请求的包。`openkylin-archive-anything` 用于安装额外 PPA 配置和密钥，因此已从清单移除。默认配置也移除了 `nile-proposed` 和跨发行版的 Yangtze PPA。

引导程序从官方 HTTPS 源下载 Nile 索引所列的密钥包，先验证固定的包 SHA-256，再提取并验证归档公钥，上游身份是 `openKylin Archive Signing Key <release-team@openkylin.top>`。公钥取自官方 keyring 包的 `/usr/share/keyrings/openkylin-archive-keyring.gpg`。其 SHA-256 为 `5743a461eaad03a40caddfb115d8dc77663e6565c2161c470dc5a94ea98df1f2`。Nile 自身已签名的软件包索引提供的 `2022.05.12-ok1` 与归档池中 `2022.05.12-ok3` 的该公钥文件逐字节一致。[官方 keyring 包目录](https://archive.openkylin.top/openkylin/pool/main/o/openkylin-keyring/)

每条源均以 `signed-by` 限定完整指纹 `09FFC10EA273DD29A986B1108B313CEAFF592D96`。宿主 APT 用临时提取的公钥引导，镜像内的 APT 使用随发行版安装的 openkylin-keyring。验签、索引或依赖解析失败会终止构建。可独立复核归档签名：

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

针对 master 的 PR 和推送会按构建相关路径触发原生 amd64 / arm64 runner 并行构建 standard 和 minimal。CI 还会校验 SHA-256，并将每份归档导入 Docker 启动容器，核对容器内架构和系统身份。手动触发也只构建并上传 Actions artifacts。发布需维护者单独推送与 `version.txt` 一致的 `v<版本>` 标签；仅该事件在两个构建成功后取得发布写权限，校验并收齐两个架构的 standard、minimal 归档及 manifest 后创建 Release。普通 PR 和 master 推送不会创建 Release。

### Actions 调度与上游监控

`config/targets.json` 维护经过验证的目标和原生 runner。调度器在运行前用固定的 openKylin 公钥验证三个套件的 InRelease，检查 Origin、Suite、目标架构和每个组件的 Packages.gz 摘要。新增目标还需通过构建脚本与真实归档测试。

- PR、master 推送和版本标签运行完整矩阵。手动触发可按发行版、架构和 profile 筛选。例如 `gh workflow run build-rootfs.yml -f release=nile -f arch=arm64 -f profile=minimal`。
- 每天 UTC 19:23（北京时间次日 03:23）检查上游。架构索引有变化时重建该架构的两个 profile。指纹包含源码树、目标配置和已签名的索引摘要。只有同一仓库、同一分支的指定监控工作流成功结束且对应附件仍有效时才跳过；摘要一致的已有产物链接写入运行摘要。产物保留七天，到期后重新构建。监控构建结束时再次验签并核对指纹。发行版使用滚动软件源，指纹用于变更检测，不能证明字节级可复现。
- 使用 `-f incremental=true` 可手动执行同一流程。监控和手动运行只上传 Actions 产物。由 GitHub 在仓库默认分支运行定时任务，具体开始时间受排队影响。
- 解包副本实际安装、运行并卸载 hello，模拟 APT 升级。原始归档分别在 Docker 和 Podman 中离线启动。运行摘要记录阶段耗时、归档大小、包数、宿主内核。此处的内核版本指 runner 实际运行的内核。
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

## LinuxKernelBuilder 平台消费接口

Docker、WSL 和调度器可调用本仓库的 composite action `platform-source`。输入 arch（amd64 或 arm64）与尚不存在的 directory，输出 archive 的绝对路径及 sha256。v1.2.0 minimal 固定资产经过摘要校验后才对调用方可见。需要重编用户空间时调用原有 native.yml。
