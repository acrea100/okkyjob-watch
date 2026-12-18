import re
from urllib.parse import parse_qs, urlencode, urlparse

import requests
from bs4 import BeautifulSoup

# '게시물 없음' 화면 문구 (공백 제거 기준)
EMPTY_MARKS = ("현재 등록된 구인정보가 없습니다.", "글이없습니다")


def fetch(cfg):
    
    if cfg.get("url"):
        url = cfg["url"]
    else:
        params = [("bo_table", cfg["bo_table"])]
        if cfg.get("sca"):
            params.append(("sca", cfg["sca"]))
        for d in cfg.get("do", []):
            params.append(("do[]", d))
        url = f"https://sism.co.kr/bbs/board.php?{urlencode(params)}"
    parts = urlparse(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    bo = parse_qs(parts.query).get("bo_table", [""])[0]

    id_query = re.compile(r"[?&]wr_id=(\d+)")
    id_path = re.compile(rf"/{re.escape(bo)}/(\d+)(?:[?#]|$)")   # 짧은 주소 설정 대비

    r = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; okky-watch/1.0)"},
        timeout=(10, 30),
    )
    r.raise_for_status()
    if not r.encoding or r.encoding.lower() == "iso-8859-1":
        r.encoding = r.apparent_encoding           # 한글 깨짐 방지
    soup = BeautifulSoup(r.text, "html.parser")

    items = {}
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "#c_" in href:                          # 댓글 수 링크는 제외
            continue
        m = id_query.search(href) or id_path.search(href)
        if not m:
            continue
        title = " ".join(a.get_text(" ", strip=True).split())
        if not title or re.fullmatch(r"\[?\d+\]?", title):
            continue
        link = f"{origin}/bbs/board.php?bo_table={bo}&wr_id={m.group(1)}"
        if link not in items or len(title) > len(items[link]):
            items[link] = title

    if items:
        return items, True, url

    plain = re.sub(r"\s", "", soup.get_text())
    return {}, any(mk in plain for mk in EMPTY_MARKS), url