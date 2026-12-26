#!/usr/bin/env python3
"""Local TF2 Craft Tracker v1 core.

Fetches the TF2 item schema and a player's inventory, then exports one row per
owned craft-catalog hat. API credentials are read from environment/.env only.
No background polling and no parallel requests.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = "https://api.steampowered.com/IEconItems_440"
USER_AGENT = "TF2-Craft-Tracker/1.0"
REQUEST_TIMEOUT = 30
MIN_REQUEST_INTERVAL = 2.0
RETRY_WAITS = (30, 120)  # at most two retries
RATE_LIMIT_FALLBACK_WAIT = 300
CLASSES = ["Scout", "Soldier", "Pyro", "Demoman", "Heavy", "Engineer", "Medic", "Sniper", "Spy"]

# Steam/TF2 attribute definition indexes.
ATTR_PAINT = 142
ATTR_CRAFTER_ACCOUNT_ID = 228
ATTR_CRAFT_NUMBER = 229

# Paint names are loaded from the bundled local tf2_paints.json file.
# Both RED and BLU RGB values of a team paint map to the same display name.
def load_paint_names():
    path = Path(__file__).with_name("tf2_paints.json")
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    values = data.get("rgb_values", {})
    return {int(rgb): entry["name"] for rgb, entry in values.items()}


PAINT_NAMES = load_paint_names()

# The live schema changed Large Luchadore's item type to a mask/head-skin,
# while TF2 Backpack Examiner still identifies it as craft-class hat.
# Preserve it explicitly as part of this user's curated craft catalog.
MANUAL_DEFINDEX_OVERRIDES = {"large luchadore": [380]}


def name_key(name: object) -> str:
    value = str(name or "").strip().replace("’", "'").lower()
    if value.startswith("the "):
        value = value[4:]
    value = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))
    return " ".join(value.split())


def as_int(value):
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def env_value(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    env_path = Path(__file__).with_name(".env")
    if not env_path.exists():
        return ""
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, sep, raw = line.partition("=")
        if sep and key.strip() == name:
            raw = raw.strip()
            if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
                raw = raw[1:-1]
            return raw.split("#", 1)[0].strip()
    return ""


class SteamClient:
    def __init__(self, api_key: str, timeout: int = REQUEST_TIMEOUT):
        self.api_key = api_key
        self.timeout = timeout
        self.last_request_at = 0.0

    def _wait_turn(self):
        elapsed = time.monotonic() - self.last_request_at
        remaining = MIN_REQUEST_INTERVAL - elapsed
        if remaining > 0:
            time.sleep(remaining)

    @staticmethod
    def _retry_after_seconds(error: HTTPError):
        header = error.headers.get("Retry-After") if error.headers else None
        if not header:
            return None
        try:
            return max(0.0, float(header))
        except ValueError:
            try:
                dt = parsedate_to_datetime(header)
                return max(0.0, (dt - datetime.now(timezone.utc)).total_seconds())
            except Exception:
                return None

    def fetch_json(self, endpoint: str, params: dict):
        query = dict(params)
        query["key"] = self.api_key
        url = f"{API}/{endpoint}/v1/?{urlencode(query)}"
        for attempt in range(3):  # initial request + max two retries
            self._wait_turn()
            request = Request(url, headers={"User-Agent": USER_AGENT})
            self.last_request_at = time.monotonic()
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    return json.load(response)
            except HTTPError as exc:
                if exc.code == 429:
                    wait = self._retry_after_seconds(exc)
                    wait = max(RATE_LIMIT_FALLBACK_WAIT, wait or 0)
                    raise RuntimeError(
                        f"Steam вернул HTTP 429. Запросы остановлены; повторить можно не раньше чем через {int(wait)} сек."
                    ) from exc
                if exc.code in (401, 403):
                    raise RuntimeError(f"Steam вернул HTTP {exc.code}: проверь API Key и доступ к данным.") from exc
                if exc.code not in (500, 502, 503, 504) or attempt >= 2:
                    raise RuntimeError(f"{endpoint}: HTTP {exc.code}") from exc
                time.sleep(RETRY_WAITS[attempt])
            except (URLError, TimeoutError, OSError) as exc:
                if attempt >= 2:
                    raise RuntimeError(f"{endpoint}: ошибка соединения со Steam API: {exc}") from exc
                time.sleep(RETRY_WAITS[attempt])
        raise RuntimeError(f"{endpoint}: исчерпаны попытки запроса")

    def get_schema(self):
        start = 0
        all_items = []
        visited = set()
        while True:
            response = self.fetch_json("GetSchemaItems", {"language": "en", "start": start})
            result = response.get("result", {})
            status = as_int(result.get("status"))
            if status not in (None, 1):
                raise RuntimeError(f"GetSchemaItems: status={status}")
            chunk = result.get("items", [])
            if not isinstance(chunk, list):
                raise RuntimeError("GetSchemaItems: некорректный список items")
            all_items.extend(chunk)
            next_start = as_int(result.get("next"))
            if not next_start or next_start in visited or not chunk:
                break
            visited.add(next_start)
            start = next_start
        if len(all_items) < 500:
            raise RuntimeError(f"Схема Steam неполная: получено только {len(all_items)} записей")
        return all_items

    def get_player_items(self, steam_id64: str):
        response = self.fetch_json("GetPlayerItems", {"steamid": steam_id64})
        result = response.get("result", {})
        if as_int(result.get("status")) != 1:
            raise RuntimeError(
                "GetPlayerItems не вернул успешный статус. Проверь открытость инвентаря TF2 и SteamID64."
            )
        items = result.get("items")
        if not isinstance(items, list):
            raise RuntimeError("GetPlayerItems: отсутствует корректный массив items")
        if not items:
            raise RuntimeError("Steam вернул пустой инвентарь; экспорт остановлен, чтобы не затереть предыдущие данные")
        return items


def load_json_items(path: str):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return raw
    result = raw.get("result", raw) if isinstance(raw, dict) else {}
    items = result.get("items", [])
    if not isinstance(items, list):
        raise ValueError(f"В {path} нет массива items")
    return items


def get_attr(item: dict, defindex: int):
    for attr in item.get("attributes", []) or []:
        if as_int(attr.get("defindex")) == defindex:
            return attr
    return None


def paint_name(item: dict) -> str:
    attr = get_attr(item, ATTR_PAINT)
    if not attr:
        return "Нет"
    # For TF2 paint (set item tint RGB), Steam returns `value` as the
    # IEEE-754 bit representation, while `float_value` contains the actual
    # packed RGB integer. Prefer float_value; using value creates bogus colors.
    value = as_int(attr.get("float_value"))
    if value is None:
        value = as_int(attr.get("value"))
    if value is None:
        return "Неизвестное значение краски"
    if value in PAINT_NAMES:
        return PAINT_NAMES[value]
    # Steam's paint attribute is an RGB decimal value.
    rgb = value & 0xFFFFFF
    return f"Неизвестная краска (#{rgb:06X})"


def item_level(item: dict):
    return as_int(item.get("level"))


def craft_number(item: dict):
    attr = get_attr(item, ATTR_CRAFT_NUMBER)
    if not attr:
        return ""
    value = as_int(attr.get("value"))
    if value is None:
        value = as_int(attr.get("float_value"))
    return value if value is not None else ""


def is_crafted_by(item: dict, account_id: int) -> bool:
    attr = get_attr(item, ATTR_CRAFTER_ACCOUNT_ID)
    if not attr:
        return False
    value = as_int(attr.get("value"))
    if value is None:
        value = as_int(attr.get("float_value"))
    return value is not None and (value & 0xFFFFFFFF) == account_id


def build_catalog_maps(schema: list, catalog: dict):
    schema_by_name = defaultdict(set)
    schema_by_def = {}
    for entry in schema:
        name = entry.get("item_name") or entry.get("name")
        defindex = as_int(entry.get("defindex"))
        if not name or defindex is None:
            continue
        key = name_key(name)
        schema_by_name[key].add(defindex)
        schema_by_def[defindex] = entry

    catalog_by_key = {}
    allowed_defindices = {}
    for entry in catalog.get("items", []):
        key = name_key(entry.get("name"))
        catalog_by_key[key] = entry
        defs = set(schema_by_name.get(key, set()))
        defs.update(MANUAL_DEFINDEX_OVERRIDES.get(key, []))
        if defs:
            allowed_defindices[key] = defs
    def_to_key = {}
    for key, defs in allowed_defindices.items():
        for defindex in defs:
            def_to_key[defindex] = key
    return catalog_by_key, allowed_defindices, def_to_key, schema_by_def


def process_inventory(schema: list, inventory: list, catalog: dict, account_id: int):
    catalog_by_key, allowed_defs, def_to_key, schema_by_def = build_catalog_maps(schema, catalog)
    rows = []
    counts_by_key = Counter()
    crafted_by_key = Counter()
    for item in inventory:
        defindex = as_int(item.get("defindex"))
        key = def_to_key.get(defindex)
        if key is None:
            continue
        baseline = catalog_by_key[key]
        schema_item = schema_by_def.get(defindex, {})
        item_name = baseline.get("name") or schema_item.get("item_name") or schema_item.get("name")
        maker = is_crafted_by(item, account_id)
        counts_by_key[key] += 1
        if maker:
            crafted_by_key[key] += 1
        rows.append({
            "Asset ID": str(item.get("id", "")),
            "Название": item_name,
            "Категория": baseline.get("category") or "Unknown class",
            "Defindex": defindex,
            "Paint": paint_name(item),
            "Level": item_level(item) if item_level(item) is not None else "",
            "Craft #": craft_number(item),
            "Crafted by Me": "Да" if maker else "Нет",
            "Способ": baseline.get("recipe") or "Стандартная ковка",
        })

    total_names = len(catalog_by_key)
    owned_names = len(counts_by_key)
    total_instances = len(rows)
    duplicate_instances = sum(max(count - 1, 0) for count in counts_by_key.values())
    crafted_instances = sum(crafted_by_key.values())
    summary = {
        "total_catalog_names": total_names,
        "owned_unique_names": owned_names,
        "inventory_hat_instances": total_instances,
        "duplicate_instances": duplicate_instances,
        "crafted_by_me_instances": crafted_instances,
        "collection_progress_percent": round((owned_names / total_names * 100), 2) if total_names else 0,
        "names_without_schema_defindex": sorted(
            catalog_by_key[key].get("name", key)
            for key in catalog_by_key
            if not allowed_defs.get(key)
        ),
        "unmatched_inventory_items_excluded": len(inventory) - len(rows),
    }
    rows.sort(key=lambda row: (row["Название"].casefold(), row["Asset ID"]))
    return rows, summary


def write_outputs(output_dir: Path, rows: list, summary: dict, steam_id64: str):
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "tf2_inventory_items.csv"
    json_path = output_dir / "tf2_last_successful_sync.json"
    summary_path = output_dir / "tf2_collection_summary.json"
    fields = ["Asset ID", "Название", "Категория", "Defindex", "Paint", "Level", "Craft #", "Crafted by Me", "Способ"]
    temp_csv = csv_path.with_suffix(".csv.tmp")
    with temp_csv.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    temp_csv.replace(csv_path)
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    payload = {"steamid64": steam_id64, "updated_at": stamp, "summary": summary, "items": rows}
    temp_json = json_path.with_suffix(".json.tmp")
    temp_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_json.replace(json_path)
    summary_path.write_text(json.dumps({"steamid64": steam_id64, "updated_at": stamp, **summary}, ensure_ascii=False, indent=2), encoding="utf-8")
    return csv_path, json_path, summary_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-key", default="", help="Steam Web API key; preferably set STEAM_API_KEY in .env")
    parser.add_argument("--steam-id64", default="", help="SteamID64; preferably set STEAM_ID64 in .env")
    parser.add_argument("--catalog", default=str(Path(__file__).with_name("tf2_craft_catalog.json")))
    parser.add_argument("--output-dir", default=str(Path(__file__).with_name("output")))
    parser.add_argument("--schema-json", help="Use a previously saved GetSchemaItems response (offline test)")
    parser.add_argument("--inventory-json", help="Use a previously saved GetPlayerItems response (offline test)")
    args = parser.parse_args()

    api_key = args.api_key.strip() or env_value("STEAM_API_KEY")
    steam_id64 = args.steam_id64.strip() or env_value("STEAM_ID64")
    if not steam_id64.isascii() or not steam_id64.isdecimal() or len(steam_id64) != 17:
        parser.error("SteamID64 должен состоять ровно из 17 цифр")
    account_id = int(steam_id64) - 76561197960265728
    if not 0 < account_id <= 0xFFFFFFFF:
        parser.error("Указан некорректный индивидуальный SteamID64")
    if not api_key and not (args.schema_json and args.inventory_json):
        parser.error("Укажи STEAM_API_KEY или передай оба JSON-файла для офлайн-теста")

    try:
        catalog = json.loads(Path(args.catalog).read_text(encoding="utf-8"))
        if args.schema_json and args.inventory_json:
            schema = load_json_items(args.schema_json)
            inventory = load_json_items(args.inventory_json)
        else:
            client = SteamClient(api_key)
            schema = client.get_schema()
            inventory = client.get_player_items(steam_id64)
        rows, summary = process_inventory(schema, inventory, catalog, account_id)
        if not rows:
            raise RuntimeError("В инвентаре не найдено ни одной шапки из каталога; предыдущий успешный экспорт сохранён")
        paths = write_outputs(Path(args.output_dir), rows, summary, steam_id64)
        print("Синхронизация завершена")
        print(f"Всего наименований в каталоге: {summary['total_catalog_names']}")
        print(f"Имеется уникальных наименований: {summary['owned_unique_names']}")
        print(f"Экземпляров шапок: {summary['inventory_hat_instances']}")
        print(f"Дубликатов сверх первого экземпляра: {summary['duplicate_instances']}")
        print(f"Скрафтил лично: {summary['crafted_by_me_instances']}")
        print(f"Прогресс коллекции: {summary['collection_progress_percent']:.2f}%")
        print("CSV:", paths[0])
        print("Кэш:", paths[1])
        if summary["names_without_schema_defindex"]:
            print("ВНИМАНИЕ: не сопоставлены с Defindex:", ", ".join(summary["names_without_schema_defindex"]))
    except (OSError, ValueError, KeyError, RuntimeError, HTTPError, URLError) as exc:
        print("Ошибка:", exc, file=sys.stderr)
        cache_path = Path(args.output_dir) / "tf2_last_successful_sync.json"
        if cache_path.is_file():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                cached_summary = cached.get("summary", {})
                print("\nПоказаны данные последней успешной синхронизации — ОНИ МОГУТ БЫТЬ УСТАРЕВШИМИ.")
                print("Последнее успешное обновление:", cached.get("updated_at", "неизвестно"))
                print("Прогресс коллекции:", str(cached_summary.get("collection_progress_percent", "—")) + "%")
                print("Имеется наименований:", cached_summary.get("owned_unique_names", "—"))
                print("Дубликатов:", cached_summary.get("duplicate_instances", "—"))
            except (OSError, ValueError):
                print("Не удалось прочитать локальный кэш предыдущей синхронизации.")
        sys.exit(1)


if __name__ == "__main__":
    main()
