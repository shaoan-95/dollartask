
import json
import re
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

JOBS_FILE = Path("jobs.json")
SOURCE_URL = "https://humanswanted.io/projects/in/taiwan"
TAIPEI = ZoneInfo("Asia/Taipei")


class JobLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.href = None
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.href = href
                self.parts = []

    def handle_data(self, data):
        if self.href:
            value = data.strip()
            if value:
                self.parts.append(value)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, " ".join(self.parts)))
            self.href = None
            self.parts = []


def fetch_source():
    request = Request(
        SOURCE_URL,
        headers={"User-Agent": "Mozilla/5.0 DollarTask"}
    )
    with urlopen(request, timeout=25) as response:
        return response.read(5_000_000).decode(
            "utf-8", errors="replace"
        )


def load_jobs():
    if not JOBS_FILE.exists():
        return []

    data = json.loads(JOBS_FILE.read_text(encoding="utf-8"))

    if not isinstance(data, list):
        raise RuntimeError("jobs.json 格式錯誤")

    return data


def main():
    now = datetime.now(TAIPEI)
    today = now.date().isoformat()

    jobs = load_jobs()

    known_urls = {
        urldefrag(str(job.get("url", "")))[0]
        for job in jobs
        if isinstance(job, dict) and job.get("url")
    }

    parser = JobLinks()
    parser.feed(fetch_source())

    new_jobs = []
    seen = set()

    for href, title in parser.links:
        url = urldefrag(urljoin(SOURCE_URL, href))[0]
        parsed = urlparse(url)

        if parsed.scheme != "https":
            continue

        if parsed.netloc not in (
            "humanswanted.io",
            "www.humanswanted.io"
        ):
            continue

        if not parsed.path.startswith("/jobs/"):
            continue

        if url in known_urls or url in seen:
            continue

        seen.add(url)

        if not title:
            title = parsed.path.rstrip("/").split("/")[-1]
            title = re.sub(r"[-_]+", " ", title).title()

        new_jobs.append({
            "id": "hw-" + re.sub(
                r"[^a-z0-9]+", "-",
                parsed.path.lower()
            ).strip("-")[-90:],
            "title": title[:180],
            "platform": "待確認",
            "url": url,
            "task_type": "AI 訓練／評估",
            "eligibility": "第三方索引列出台灣；資格待官方確認",
            "compensation": "未公開／待確認",
            "last_verified": today,
            "expires_at": None,
            "deadline_verified": False,
            "official_status": "unknown",
            "official_status_verified": False,
            "status": "pending_verification",
            "countdown": "待確認",
            "discovery_source": SOURCE_URL,
            "discovered_at": now.isoformat()
        })

    jobs.extend(new_jobs)

    JOBS_FILE.write_text(
        json.dumps(jobs, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )

    print("DollarTask 每日收集完成")
    print("新增候選職缺：", len(new_jobs))
    print("資料庫總筆數：", len(jobs))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("本次收集失敗，保留原有資料：", error)
