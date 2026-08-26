#!/usr/bin/env python3
"""Reproduce how the assignment spec (100 apps / 10 categories) was pulled from the
public Notion page. Notion pages are client-side rendered, so a plain GET returns an
empty shell; the actual content lives behind Notion's internal loadCachedPageChunk API,
which is reachable unauthenticated for public pages. This script hits that endpoint
directly and walks the returned block tree, resolving simple-table blocks (the 10
category tables) into rows.

Usage:
    python3 scripts/fetch_assignment.py > data/assignment_tables.json
"""
import json
import sys
import time
import urllib.request

PAGE_HOST = "https://composio.notion.site"
PAGE_ID = "391f261a-6dfe-80e9-946b-ee899d3a3762"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


def _post(cursor):
    body = json.dumps(
        {
            "page": {"id": PAGE_ID},
            "limit": 200,
            "cursor": cursor,
            "chunkNumber": 0,
            "verticalColumns": False,
        }
    ).encode()
    req = urllib.request.Request(
        f"{PAGE_HOST}/api/v3/loadCachedPageChunk",
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": UA},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def fetch_all_blocks():
    """Paginate loadCachedPageChunk until the cursor stack is empty."""
    blocks = {}
    cursor = {"stack": []}
    seen_cursors = set()
    for _ in range(10):  # hard cap so a bug can't loop forever
        data = _post(cursor)
        blocks.update(data.get("recordMap", {}).get("block", {}))
        cursor = data.get("cursor", {"stack": []})
        key = json.dumps(cursor, sort_keys=True)
        if not cursor.get("stack") or key in seen_cursors:
            break
        seen_cursors.add(key)
        time.sleep(0.2)
    return blocks


def extract_text(prop):
    if not prop:
        return ""
    return "".join(run[0] for run in prop if run and isinstance(run, list))


def walk(blocks, block_id, depth=0, out=None):
    if out is None:
        out = []
    entry = blocks.get(block_id)
    val = entry.get("value", {}).get("value") if entry else None
    if not val:
        return out

    if val.get("type") == "table":
        col_order = val.get("format", {}).get("table_block_column_order", [])
        rows = []
        for child_id in val.get("content", []):
            child = blocks.get(child_id)
            cval = child.get("value", {}).get("value") if child else None
            if cval and cval.get("type") == "table_row":
                row_props = cval.get("properties", {})
                rows.append([extract_text(row_props.get(cid)) for cid in col_order])
        out.append({"depth": depth, "type": "table", "rows": rows})
        return out

    title = extract_text(val.get("properties", {}).get("title"))
    out.append({"depth": depth, "type": val.get("type"), "text": title})
    for child_id in val.get("content", []) or []:
        walk(blocks, child_id, depth + 1, out)
    return out


def main():
    blocks = fetch_all_blocks()
    tree = walk(blocks, PAGE_ID)
    json.dump(tree, sys.stdout, indent=2)


if __name__ == "__main__":
    main()
