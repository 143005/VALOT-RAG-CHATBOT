import asyncio
import json
import os
import re
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

BASE_URL = "https://www.vlr.gg"
DATA_DIR = Path(__file__).resolve().parent / "data"
AGENTS_PATCHES_PATH = DATA_DIR / "agents_patches.json"
VCT_ESPORTS_PATH = DATA_DIR / "vct_esports.json"
MERGED_OUTPUT_PATH = DATA_DIR / "valorant_all_data.json"

# 영문 요원명 -> 한글(영문) 매핑 테이블
AGENT_KR_MAP = {
    "astra": "아스트라(Astra)",
    "breach": "브리치(Breach)",
    "brimstone": "브림스톤(Brimstone)",
    "chamber": "체임버(Chamber)",
    "clove": "클로브(Clove)",
    "cypher": "사이퍼(Cypher)",
    "deadlock": "데드록(Deadlock)",
    "fade": "페이드(Fade)",
    "gekko": "게코(Gekko)",
    "harbor": "하버(Harbor)",
    "hush": "허시(Hush)",
    "iso": "아이소(Iso)",
    "jett": "제트(Jett)",
    "kayo": "케이/오(KAY/O)",
    "kay/o": "케이/오(KAY/O)",
    "killjoy": "킬조이(Killjoy)",
    "miks": "믹스(Miks)",
    "neon": "네온(Neon)",
    "omen": "오멘(Omen)",
    "phoenix": "피닉스(Phoenix)",
    "raze": "레이즈(Raze)",
    "reyna": "레이나(Reyna)",
    "sage": "세이지(Sage)",
    "skye": "스카이(Skye)",
    "sova": "소바(Sova)",
    "tejo": "테호(Tejo)",
    "veto": "베토(Veto)",
    "viper": "바이퍼(Viper)",
    "vyse": "바이스(Vyse)",
    "waylay": "웨이레이(Waylay)",
    "yoru": "요루(Yoru)",
}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def format_agent_label(raw_name: str) -> str:
    key = raw_name.strip().lower()
    return AGENT_KR_MAP.get(key, f"{raw_name.capitalize()}({raw_name.capitalize()})")


#! TEN 탐색 함수(find_ten_event_urls) 제거 완료


async def scrape_match_detail(page, match_url: str) -> tuple[str, list[str]]:
    """개별 경기 페이지에 접속해 경기 날짜와 맵별 스코어를 파싱합니다."""
    await page.goto(match_url, wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(1.5)
    soup = BeautifulSoup(await page.content(), "html.parser")

    date_el = soup.select_one(".match-header-date .moment-tz-convert")
    match_date = clean_text(date_el.get_text()) if date_el else "날짜 미상"

    maps_played = []
    for game_div in soup.select(".vm-stats-game"):
        game_id = game_div.get("data-game-id", "")
        if not game_id or game_id == "all":
            continue

        map_name_el = game_div.select_one(".map > div > span")
        if not map_name_el:
            continue

        for span in map_name_el.select("span"):
            span.decompose()
        map_name = clean_text(map_name_el.get_text())

        scores = [clean_text(s.get_text()) for s in game_div.select(".score")]
        if len(scores) >= 2 and scores[0].isdigit() and scores[1].isdigit():
            maps_played.append(f"{map_name} ({scores[0]}:{scores[1]})")

    return match_date, maps_played


async def scrape_event_matches(page, event_name: str, matches_url: str) -> list[dict]:
    """대회의 전체 경기 목록 및 세부 결과를 수집합니다."""
    await page.goto(matches_url, wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(2.0)
    soup = BeautifulSoup(await page.content(), "html.parser")

    header_title = soup.select_one(".event-desc-inner h1.wf-title")
    if header_title:
        event_name = clean_text(header_title.get_text())

    match_links = []
    for item in soup.select("a.match-item"):
        href = item.get("href", "")
        m_id_match = re.match(r"^/(\d+)/", href)
        if not m_id_match:
            continue

        match_id = m_id_match.group(1)
        full_url = urljoin(BASE_URL, href)

        series_el = item.select_one(".match-item-event-series")
        stage = clean_text(series_el.get_text()) if series_el else "Main Event"

        team_els = item.select(".match-item-vs-team")
        if len(team_els) < 2:
            continue

        team_a_el = team_els[0].select_one(".match-item-vs-team-name")
        team_b_el = team_els[1].select_one(".match-item-vs-team-name")
        score_a_el = team_els[0].select_one(".match-item-vs-team-score")
        score_b_el = team_els[1].select_one(".match-item-vs-team-score")

        team_a = clean_text(team_a_el.get_text()) if team_a_el else "TBD"
        team_b = clean_text(team_b_el.get_text()) if team_b_el else "TBD"
        score_a = clean_text(score_a_el.get_text()) if score_a_el else "-"
        score_b = clean_text(score_b_el.get_text()) if score_b_el else "-"

        if not (score_a.isdigit() and score_b.isdigit()):
            continue

        match_links.append(
            {
                "match_id": match_id,
                "url": full_url,
                "stage": stage,
                "team_a": team_a,
                "team_b": team_b,
                "score": f"{score_a}:{score_b}",
            }
        )

    results = []
    for m in match_links:
        match_date, maps_played = await scrape_match_detail(page, m["url"])
        maps_str = ", ".join(maps_played) if maps_played else "세부 맵 기록 없음"

        doc = {
            "id": f"vct_match_{m['match_id']}",
            "title": f"[{event_name}] {m['stage']}: {m['team_a']} vs {m['team_b']}",
            "content": (
                f"{event_name} {m['stage']} 경기({match_date})에서 "
                f"{m['team_a']}와(과) {m['team_b']}가 대결하여 최종 세트 스코어 {m['score']}로 종료되었습니다. "
                f"진행된 맵 및 스코어는 {maps_str}입니다."
            ),
            "category": "VCT 대회 데이터",
            "source": "VLR.gg",
            "url": m["url"],
            "keywords": [
                "발로란트",
                "VALORANT",
                "VCT",
                event_name,
                m["stage"],
                m["team_a"],
                m["team_b"],
            ],
            "metadata": {
                "data_type": "match_result",
                "event_name": event_name,
                "match_date": match_date,
                "stage": m["stage"],
                "team_a": m["team_a"],
                "team_b": m["team_b"],
                "score": m["score"],
                "maps_played": maps_played,
            },
        }
        results.append(doc)
        print(f"  [Match 수집] {doc['id']} | {doc['title']}")

    return results


async def scrape_event_agents(page, event_name: str, agents_url: str) -> list[dict]:
    """대회의 맵별 공수 승률 및 요원 픽률 통계를 수집합니다."""
    await page.goto(agents_url, wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(2.0)
    soup = BeautifulSoup(await page.content(), "html.parser")

    header_title = soup.select_one(".event-desc-inner h1.wf-title")
    if header_title:
        event_name = clean_text(header_title.get_text())

    event_slug = slugify(event_name)
    table = soup.select_one("table.wf-table.mod-pr-global")
    if not table:
        print(f"  [경고] {event_name}의 요원 통계 테이블을 찾지 못했습니다.")
        return []

    agent_headers = []
    for th in table.select("thead th"):
        img = th.select_one("img")
        if img:
            raw_agent = img.get("alt") or os.path.splitext(os.path.basename(img.get("src", "")))[0]
            agent_headers.append(raw_agent.strip())

    results = []
    rows = table.select("tbody tr")
    for idx, row in enumerate(rows):
        cells = row.select("td")
        if len(cells) < 4:
            continue

        map_name = clean_text(cells[0].get_text())
        if not map_name or map_name.lower() == "all maps":
            continue

        games_text = re.sub(r"[^\d]", "", cells[1].get_text())
        games_played = int(games_text) if games_text else 0

        atk_text = re.sub(r"[^\d.]", "", cells[2].get_text())
        def_text = re.sub(r"[^\d.]", "", cells[3].get_text())
        atk_rate = float(atk_text) if atk_text else 0.0
        def_rate = float(def_text) if def_text else 0.0

        agent_pick_rates = {}
        rate_cells = cells[4:]
        for a_name, r_cell in zip(agent_headers, rate_cells):
            pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", r_cell.get_text())
            if pct_match:
                val = float(pct_match.group(1))
                formatted_val = f"{int(val)}%" if val.is_integer() else f"{val}%"
                agent_pick_rates[format_agent_label(a_name)] = formatted_val

        sorted_agents = sorted(
            agent_pick_rates.items(),
            key=lambda x: float(x[1].replace("%", "")),
            reverse=True,
        )
        top_5_str = ", ".join(f"{label}({rate})" for label, rate in sorted_agents[:5])

        map_slug = slugify(map_name)
        doc = {
            "id": f"vct_stat_{event_slug}_{map_slug}_{idx}",
            "title": f"[{event_name}] {map_name} 맵 통계 및 요원 픽률",
            "content": (
                f"{event_name}의 {map_name} 맵 통계(총 {games_played}회 플레이)에서 "
                f"공격(ATK) 승률은 {atk_rate}%, 수비(DEF) 승률은 {def_rate}%입니다. "
                f"주요 요원 픽률은 {top_5_str} 순입니다."
            ),
            "category": "VCT 대회 데이터",
            "source": "VLR.gg",
            "url": agents_url,
            "keywords": [
                "발로란트",
                "VALORANT",
                "VCT",
                "요원 픽률",
                "공수 승률",
                event_name,
                map_name,
            ],
            "metadata": {
                "data_type": "map_agent_stats",
                "event_name": event_name,
                "map_name": map_name,
                "games_played": str(games_played),
                "attack_win_rate": f"{atk_rate}%",
                "defense_win_rate": f"{def_rate}%",
                "agent_pick_rates": dict(sorted_agents),
            },
        }
        results.append(doc)
        print(f"  [Stat 수집] {doc['id']} | {doc['title']}")

    return results


def merge_vct_json(new_items: list[dict], filepath: Path = VCT_ESPORTS_PATH) -> list[dict]:
    """기존 vct_esports.json을 불러와 id 기준으로 중복 없이 병합 후 저장하고 전체 리스트를 반환합니다."""
    filepath.parent.mkdir(parents=True, exist_ok=True)

    existing_items = []
    if filepath.exists():
        with open(filepath, "r", encoding="utf-8") as f:
            try:
                existing_items = json.load(f)
            except json.JSONDecodeError:
                existing_items = []

    merged_map = {item["id"]: item for item in existing_items if "id" in item}
    added_count = 0
    updated_count = 0

    for item in new_items:
        if item["id"] in merged_map:
            updated_count += 1
        else:
            added_count += 1
        merged_map[item["id"]] = item

    merged_list = list(merged_map.values())
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(merged_list, f, ensure_ascii=False, indent=2)

    print(
        f"\n[1단계 저장 완료] {filepath.name} | 기존: {len(existing_items)}건, "
        f"신규 추가: {added_count}건, 갱신: {updated_count}건, 총합: {len(merged_list)}건"
    )
    return merged_list


def build_unified_dataset(vct_esports: list[dict]):
    """agents_patches.json과 갱신된 vct_esports 데이터를 통합하여 valorant_all_data.json을 생성합니다."""
    if not AGENTS_PATCHES_PATH.exists():
        print(f"[경고] {AGENTS_PATCHES_PATH} 파일이 없어 VCT 데이터만으로 통합 JSON을 생성합니다.")
        agents_patches = []
    else:
        with open(AGENTS_PATCHES_PATH, "r", encoding="utf-8") as f:
            agents_patches = json.load(f)

    patch_docs = [d for d in agents_patches if d.get("category") == "patch_note"]
    agent_docs = [d for d in agents_patches if d.get("category") == "agent"]
    stat_docs = [d for d in vct_esports if d.get("metadata", {}).get("data_type") == "map_agent_stats"]

    enriched_agents = []
    for agent in agent_docs:
        agent_name = agent["metadata"]["agent_name"]
        role = agent["metadata"]["role"]

        matched_patches = []
        for patch in patch_docs:
            ver = patch["metadata"].get("patch_version", "")
            updates = patch["metadata"].get("agent_updates", "")
            if agent_name in updates:
                matched_patches.append(f"- 패치 {ver}: {updates.strip()}")

        patch_summary = "\n".join(matched_patches) if matched_patches else "최근 패치(12.07~13.11) 내역 없음"

        pick_lines = []
        for stat in stat_docs:
            event_name = stat["metadata"].get("event_name", "VCT")
            map_name = stat["metadata"].get("map_name", "")
            pick_rates = stat["metadata"].get("agent_pick_rates", {})
            for k, rate in pick_rates.items():
                if agent_name in k:
                    pick_lines.append(f"[{event_name}] {map_name}: {rate}")

        vct_summary = ", ".join(pick_lines) if pick_lines else "VCT 대회 통계 없음"

        new_content = (
            f"요원명: {agent_name} ({role})\n"
            f"[최근 패치노트 업데이트 내역]\n{patch_summary}\n"
            f"[VCT 주요 대회 맵별 픽률]\n{vct_summary}"
        )

        updated_agent = dict(agent)
        updated_agent["content"] = new_content
        updated_agent["keywords"] = list(set(agent.get("keywords", []) + ["패치노트", "VCT", "픽률", "추천"]))
        updated_agent["metadata"]["recent_patches_count"] = len(matched_patches)
        updated_agent["metadata"]["vct_pick_summary"] = vct_summary
        enriched_agents.append(updated_agent)

    unified_docs = enriched_agents + patch_docs + vct_esports

    with open(MERGED_OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(unified_docs, f, ensure_ascii=False, indent=2)

    print(
        f"[2단계 통합 완료] {MERGED_OUTPUT_PATH} | "
        f"요원({len(enriched_agents)}) + 패치노트({len(patch_docs)}) + VCT({len(vct_esports)}) = 총 {len(unified_docs)}건"
    )


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
        )
        page = await context.new_page()

        #! TEN 탐색 로직을 제외하고 Red Bull Home Ground 2026만 단독 지정
        target_events = [
            {
                "event_name": "Red Bull Home Ground 2026",
                "matches_url": "https://www.vlr.gg/event/matches/3121/red-bull-home-ground-2026/?series_id=all&group=all",
                "agents_url": "https://www.vlr.gg/event/agents/3121/red-bull-home-ground-2026",
            }
        ]

        all_collected = []
        for event in target_events:
            print(f"\n=== 수집 시작: {event['event_name']} ===")
            matches = await scrape_event_matches(page, event["event_name"], event["matches_url"])
            stats = await scrape_event_agents(page, event["event_name"], event["agents_url"])
            all_collected.extend(matches)
            all_collected.extend(stats)

        await browser.close()

    # 1단계: 기존 vct_esports.json과 병합
    merged_vct = merge_vct_json(all_collected, VCT_ESPORTS_PATH)

    # 2단계: agents_patches.json과 합쳐 최종 통합 JSON 생성
    build_unified_dataset(merged_vct)


if __name__ == "__main__":
    asyncio.run(main())