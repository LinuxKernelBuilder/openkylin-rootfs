"""Render the public, read-only build center from GitHub API snapshots."""
import datetime as dt
from html import escape
import json
from pathlib import Path
import statistics
import sys


def link(url, label):
    return f'<a href="{escape(url, quote=True)}">{escape(label)}</a>'


def table(headers, rows):
    return ('<table><thead><tr>' + ''.join(f'<th>{h}</th>' for h in headers) +
            '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in row) + '</tr>'
                                             for row in rows) + '</tbody></table>')


def render(latest, runs, reports):
    duration = []
    completed = [r for r in runs if r["conclusion"] in ("success", "failure", "timed_out")]
    for run in completed:
        start, end = [dt.datetime.fromisoformat(run[k].replace("Z", "+00:00"))
                      for k in ("run_started_at", "updated_at")]
        duration.append((end-start).total_seconds()/60)
    success = sum(r["conclusion"] == "success" for r in completed)
    metrics = (f'{success}/{len(completed)} 次成功 · 运行耗时中位数 {statistics.median(duration):.1f} 分钟'
               if duration else '暂无已结束的运行')
    if duration:
        ordered = sorted(duration)
        metrics += f" · P95 {ordered[(95*len(ordered)+99)//100-1]:.1f} 分钟"
    latest_reports = {}
    for run in reports:
        if run["name"] != "Build rootfs" and run["event"] != "pull_request":
            latest_reports.setdefault(run["name"], run)
    channels = [[escape(name), escape(run["created_at"]), escape(run["conclusion"] or run["status"]),
                 link(run["html_url"], "日志与附件")] for name, run in latest_reports.items()]
    downloads = {a["name"]: a["browser_download_url"] for a in latest["assets"]}
    rows = []
    for name, url in sorted(downloads.items()):
        if not name.endswith(".tar.gz"):
            continue
        stem = name[:-7]
        related = [link(downloads[stem+ext], label) for ext, label in
                   [(".sha256","SHA-256"),(".manifest.tsv","包清单"),(".cdx.json","SBOM")]
                   if stem+ext in downloads]
        rows.append([link(url, name), ' · '.join(related)])
    history = [[escape(r["created_at"]), escape(r["event"]), escape(r["head_branch"] or ""),
                escape(r["conclusion"] or r["status"]), link(r["html_url"], "查看运行")]
               for r in runs]
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>openKylin Build Center</title>
<style>body{{font:16px/1.65 "IBM Plex Sans","PingFang SC",sans-serif;color:#182a36;background:#f8fafb;margin:0}}
main{{max-width:960px;margin:3rem auto;padding:0 1.2rem}} h1,h2{{line-height:1.25}}h2{{margin-top:2.5rem}}
a{{color:#075b81}}section{{overflow:auto}} table{{width:100%;border-collapse:collapse;background:white}}
td,th{{text-align:left;padding:.55rem .7rem;border-bottom:1px solid #d5dee3}}code{{overflow-wrap:anywhere}}</style><main>
<h1>openKylin Build Center</h1><p>稳定版本 {link(latest["html_url"],latest["tag_name"])} ·
{link("https://github.com/LinuxKernelBuilder/openkylin-rootfs/actions","GitHub Actions")}</p>
<section><h2>RootFS 下载</h2>{table(["归档","验证文件"],rows)}</section>
<section><h2>实验与维护报告</h2>{table(["工作流","时间（UTC）","状态","结果"],channels) if channels else "尚无默认分支报告"}</section>
<section><h2>选择构建配置</h2><label>架构 <select id="arch"><option>amd64</option><option>arm64</option></select></label>
<label>配置 <select id="profile"><option>standard</option><option>minimal</option></select></label>
<p><code id="cli"></code></p><script>
const arch=document.querySelector("#arch"),profile=document.querySelector("#profile"),cli=document.querySelector("#cli");
function update(){{cli.textContent="gh workflow run build-rootfs.yml -R LinuxKernelBuilder/openkylin-rootfs -f release=nile -f arch="+arch.value+" -f profile="+profile.value;}}
arch.onchange=profile.onchange=update;update();
</script></section>
<section><h2>最近构建</h2><p>{metrics}。统计来自下表中的已结束构建工作流，耗时包括任务排队与测试。</p>
{table(["时间（UTC）","触发","分支或标签","状态","日志"],history)}</section>
<p>{link("data.json","下载本页数据（JSON）")}</p></main></html>'''


if __name__ == "__main__":
    release = json.loads(Path(sys.argv[1]).read_text())
    runs = json.loads(Path(sys.argv[2]).read_text())["workflow_runs"]
    dest = Path(sys.argv[3])
    dest.mkdir(parents=True, exist_ok=True)
    reports = json.loads(Path(sys.argv[4]).read_text())["workflow_runs"]
    (dest/"index.html").write_text(render(release, runs, reports))
    (dest/"data.json").write_text(json.dumps(dict(release=release, runs=runs, reports=reports), ensure_ascii=False))
