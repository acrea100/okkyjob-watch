import json
import re
from urllib.parse import parse_qs, urlparse

import requests
from bs4 import BeautifulSoup

# '게시물 없음' 문구 (공백 제거 기준)
EMPTY_MARKS = ("게시물이없습니다", "글이없습니다")


def text_of(node, selector):
    el = node.select_one(selector)
    return " ".join(el.get_text(" ", strip=True).split()) if el else ""


def to_html(body):
    """응답이 HTML이면 그대로, JSON이면 그 안의 HTML 문자열들을 이어 붙인다."""
    s = body.lstrip()
    if not s.startswith(("{", "[")):
        return body
    try:
        data = json.loads(s)
    except ValueError:
        return body

    chunks = []

    def walk(n):
        if isinstance(n, str):
            if "wr_id" in n or "<a" in n:
                chunks.append(n)
        elif isinstance(n, dict):
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(data)
    return "\n".join(chunks)


def fetch(cfg):
    url = cfg["url"]
    parts = urlparse(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    bo = parse_qs(parts.query).get("bo_table", [""])[0]

    id_query = re.compile(r"[?&]wr_id=(\d+)")
    id_path = re.compile(rf"/{re.escape(bo)}/(\d+)(?:[?#]|$)")   # 짧은 주소 설정 대비

    r = requests.get(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; okky-watch/1.0)",
            "Accept": "*/*",
            "Accept-Language": "ko-KR,ko;q=0.9",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": f"{origin}/bbs/board.php?bo_table={bo}",
        },
        timeout=(10, 30),
    )
    r.raise_for_status()
    if not r.encoding or r.encoding.lower() == "iso-8859-1":
        r.encoding = r.apparent_encoding           # 한글 깨짐 방지

    html = to_html(r.text)
    soup = BeautifulSoup(html, "html.parser")

    # ---- 진단 출력 (정상 확인 후 삭제) ----
    print("상태코드:", r.status_code, "| 길이:", len(r.text),
          "| 형식:", r.headers.get("Content-Type"))
    print("wr_id 횟수:", html.count("wr_id"))
    print("앞부분:", r.text[:200].replace("\n", " "))
    # ---------------------------------------

    scope = soup.select_one("div.list-area") or soup
    items = {}
    for a in scope.find_all("a", href=True):
        href = a["href"]
        if "#c_" in href:                          # 댓글 수 링크는 제외
            continue
        if "bo_table=" in href and f"bo_table={bo}" not in href:
            continue                               # 다른 게시판 글 제외
        m = id_query.search(href) or id_path.search(href)
        if not m:
            continue

        title = text_of(a, "h3") or " ".join(a.get_text(" ", strip=True).split())
        if not title or re.fullmatch(r"\[?\d+\]?", title):
            continue

        info = " · ".join(
            x for x in (
                text_of(a, ".list-sectors"),
                text_of(a, ".list-level"),
                text_of(a, ".list-local"),
            ) if x
        )
        link = f"{origin}/bbs/board.php?bo_table={bo}&wr_id={m.group(1)}"
        text = f"{title}\n{info}".strip()
        if link not in items or len(text) > len(items[link]):
            items[link] = text

    if items:
        return items, True, url

    plain = re.sub(r"\s", "", soup.get_text())
    return {}, any(mk in plain for mk in EMPTY_MARKS), url