"""下载 VCTK（HF 镜像上的 10 GB zip），单连接续传，抗超时。

现场结论（实测）
----------------
* 镜像单连接能跑到 2~3 MB/s，但会**周期性掐断**，抛 ``The read operation timed out``；
* 每次断掉只是这一段的连接没了，``raw_data.zip.part0`` 里已落盘的字节是好的，
  从断点继续 Range 请求即可——所以看到 timeout 提示不用管，它自己会接着下；
* 8 路并发反而会被整体限流到 0。

    python scripts/fetch_vctk.py            # 续传 / 下载（默认单连接）
    python scripts/fetch_vctk.py --status   # 只看进度，不下载

中断（Ctrl+C、关机、断网）后重跑同一条命令即可，会从断点继续。
下完 zip 可直接用 ``zipfile`` 逐条读，不必解压。
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import time
import urllib.request

URL = ("https://hf-mirror.com/datasets/arampacha/vctk_22kHz/"
       "resolve/main/raw_data.zip")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"


def remote_size(url: str, retries: int = 6) -> int:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": "bytes=0-0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                cr = r.headers.get("Content-Range", "")
            return int(cr.split("/")[-1])
        except Exception as exc:  # noqa: BLE001
            print(f"  探测大小失败（第 {attempt + 1} 次）：{exc}", flush=True)
            time.sleep(3 * (attempt + 1))
    raise SystemExit("连不上镜像，稍后再试")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=r"D:\datasets\vctk")
    ap.add_argument("--url", default=URL)
    ap.add_argument("--status", action="store_true", help="只看进度")
    ap.add_argument("--no-resume", action="store_true", help="删掉已下载的部分重来")
    args = ap.parse_args()

    dest = pathlib.Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    part = dest / "raw_data.zip.part"
    zip_path = dest / "raw_data.zip"

    # 兼容旧命名（之前脚本写的是 raw_data.zip.part0）
    legacy = dest / "raw_data.zip.part0"
    if legacy.exists() and not part.exists():
        legacy.rename(part)

    size = remote_size(args.url)

    if args.no_resume:
        part.unlink(missing_ok=True)

    have = part.stat().st_size if part.exists() else 0
    pct = have / size * 100
    print(f"总大小 {size / 1024**3:.2f} GB，已下载 {have / 1024**3:.2f} GB（{pct:.1f}%）")

    if args.status:
        return 0

    if have >= size:
        print("已完整，直接收尾。")
    else:
        t0 = time.time()
        base = have
        fails = 0
        while have < size:
            try:
                req = urllib.request.Request(
                    args.url, headers={"User-Agent": UA, "Range": f"bytes={have}-"})
                with urllib.request.urlopen(req, timeout=90) as r:
                    # 关键校验：镜像有时忽略 Range、直接回 200 + 整个文件，
                    # 这时若继续 append 就会把前面的数据重复一遍（实测 10.7 GB 变成 15.8 GB）。
                    if r.status != 206:
                        cr = r.headers.get("Content-Range", "")
                        print(f"  服务器返回 {r.status}（未按 Range 续传，Content-Range={cr!r}），"
                              f"丢弃已下的 {have / 1024**3:.2f} GB 从头重下 ...", flush=True)
                        # 不用 unlink：万一此刻被打断，至少文件还在，看得出发生了什么
                        with open(part, "wb"):
                            pass
                        have = 0
                        continue
                    with open(part, "ab") as f:
                        while have < size:
                            buf = r.read(1 << 20)
                            if not buf:
                                break
                            f.write(buf)
                            have += len(buf)
                            if have // (64 << 20) != (have - len(buf)) // (64 << 20):
                                el = max(time.time() - t0, 1)
                                rate = (have - base) / el
                                eta = (size - have) / rate / 60 if rate > 0 else 0
                                print(f"  {have / 1024**3:.2f}/{size / 1024**3:.2f} GB  "
                                      f"{have / size * 100:5.1f}%  {rate / 1024**2:.2f} MB/s  "
                                      f"剩余约 {eta:.0f} 分钟", flush=True)
                fails = 0
            except KeyboardInterrupt:
                print(f"\n已暂停：{have / 1024**3:.2f} GB。重跑同一条命令继续。")
                return 130
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print(f"  连接中断（{type(exc).__name__}），{min(15, 3 * fails)} 秒后从 "
                      f"{have / 1024**3:.2f} GB 处续传 ...", flush=True)
                time.sleep(min(15, 3 * fails))
                if fails >= 30:
                    print("连续失败太多次，先停。稍后重跑同一条命令。")
                    return 1

        print(f"下载完成，用时 {(time.time() - t0) / 60:.1f} 分钟")

    got = part.stat().st_size
    if got != size:
        print(f"[FAIL] 大小 {got} != {size}")
        return 1
    part.replace(zip_path)
    print(f"完成：{zip_path}  {got / 1024**3:.2f} GB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
