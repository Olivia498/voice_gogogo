# WSL 环境脚本（Kaldi / VPC2020）

给负责 **Kaldi 评测** 的同学用。两个脚本，按顺序跑，已内置本项目踩过的所有坑。

## 前置条件

| 项 | 要求 |
|---|---|
| Windows | 10/11，已启用 WSL2 且装了 Ubuntu 22.04 |
| 磁盘 | **30 GB** 以上可用（Kaldi 约 10 GB + spice + 数据） |
| 内存 | 8 GB 起，16 GB 更稳 |
| 权限 | 脚本里 `apt-get` 需要 root（WSL 默认用户就是 root） |

WSL2 还没装的话（管理员 PowerShell）：

```powershell
wsl --install -d Ubuntu-22.04      # 装完重启一次
```

装完如果 `wsl` 说「未安装」但功能已启用，说明缺 WSL 本体（新系统上是应用商店的 MSIX）：

```powershell
winget install --id 9P9TQF7MRM4R --source msstore
```

## 跑法

```bash
# 在 WSL 里，仓库根目录
bash scripts/wsl/01_setup_kaldi.sh         # 编译 Kaldi，约 60~90 分钟
bash scripts/wsl/02_setup_vpc2020.sh       # VPC2020 recipe + Python 环境，20~40 分钟

source ~/vpc2020/env.sh && source ~/vpc2020/venv/bin/activate
which compute-mfcc-feats                    # 应当有输出
```

## 脚本里固化了哪些坑

| 坑 | 处理 |
|---|---|
| WSL 里访问 GitHub 报 `GnuTLS recv error` | 先把 `eth0` 的 MTU 降到 1400 |
| `git clone kaldi` 只有 100 KB/s | 优先用 Gitee 镜像 `gitee.com/mirrors/Kaldi` |
| cub / sctk / sph2pipe 的 tar.gz 被截断 | 用 `ghfast.top` 代理预下载并做 gzip 校验 |
| `sph2pipe` 解压出的目录名不匹配 | 手动 `gcc` 编译 |
| `pip install -r requirements.txt` 后 `import numba` 段错误 | 换成 py38 可用的较新组合（numpy 1.24 / numba 0.58 / librosa 0.10） |
| `git submodule update` 卡死 | 改成逐个 `git clone` + 重试 |
| Miniconda 从官方源下不动 | 换清华镜像 |

## 还缺什么

VPC2020 的**预训练 ASV/ASR 模型**和**官方 trial 列表**需要向组织者申请（注册已截止）：

```
To: organisers@lists.voiceprivacychallenge.org
Subject: VoicePrivacy-2020
（邮件模板见 docs/handoff_kaldi.md）
```

拿到之前，可以用本仓库 `manifests/` 里的 utt_id 自建 trial 先跑通流程。
