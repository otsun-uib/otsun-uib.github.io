"""Regenera el cos d'index.html a partir de la pàgina de Notion.

Només substitueix el contingut de <div class="page-body"> ... </div></article>;
la capçalera, el CSS i el logo d'index.html es mantenen tal com estan.

Ús:  NOTION_TOKEN=... python3 scripts/sync_notion.py
"""

import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PAGE_ID = "a79fdfa7-8765-4f82-a5fd-b159b3263c28"
INDEX = Path(__file__).resolve().parent.parent / "index.html"
NOTION_VERSION = "2022-06-28"


def notion_get(path, token):
    request = urllib.request.Request(
        f"https://api.notion.com/v1/{path}",
        headers={"Authorization": f"Bearer {token}", "Notion-Version": NOTION_VERSION},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")
        hint = ""
        if error.code == 401:
            hint = " (el token no és vàlid)"
        elif error.code == 404:
            hint = (
                " (la integració no té accés a la pàgina: a Notion, "
                "'...' → Connections → afegeix la integració)"
            )
        raise RuntimeError(f"Notion ha respost {error.code}{hint}: {detail}") from None


def get_children(block_id, token):
    blocks, cursor = [], None
    while True:
        params = {"page_size": 100}
        if cursor:
            params["start_cursor"] = cursor
        data = notion_get(
            f"blocks/{block_id}/children?{urllib.parse.urlencode(params)}", token
        )
        blocks.extend(data["results"])
        if not data.get("has_more"):
            return blocks
        cursor = data.get("next_cursor")
        if not cursor:
            raise RuntimeError("Notion indica més resultats, però no dona cursor.")


def render_text(items):
    result = []
    for item in items:
        text = html.escape(item.get("plain_text", "")).replace("\n", "<br/>")
        annotations = item.get("annotations", {})
        for key, tag in [
            ("code", "code"),
            ("bold", "strong"),
            ("italic", "em"),
            ("strikethrough", "s"),
            ("underline", "u"),
        ]:
            if annotations.get(key):
                text = f"<{tag}>{text}</{tag}>"

        href = item.get("href")
        if href:
            if urllib.parse.urlparse(href).scheme not in ("http", "https", "mailto"):
                raise RuntimeError(f"Enllaç amb protocol no admès: {href}")
            text = f'<a href="{html.escape(href, quote=True)}">{text}</a>'
        result.append(text)
    return "".join(result)


def render_blocks(blocks, token):
    result = []
    for block in blocks:
        kind = block["type"]
        data = block.get(kind, {})
        bid = html.escape(block["id"], quote=True)
        text = render_text(data.get("rich_text", []))
        children = ""
        if block.get("has_children"):
            children = render_blocks(get_children(block["id"], token), token)

        if kind == "paragraph":
            out = f'<p id="{bid}" class="">{text}</p>{children}'
        elif kind in ("heading_1", "heading_2", "heading_3"):
            level = int(kind[-1])
            out = f'<h{level} id="{bid}" class="">{text}</h{level}>{children}'
        elif kind == "bulleted_list_item":
            out = (
                f'<ul id="{bid}" class="bulleted-list">'
                f'<li style="list-style-type:disc">{text}{children}</li></ul>'
            )
        elif kind == "numbered_list_item":
            out = (
                f'<ol type="1" id="{bid}" class="numbered-list">'
                f"<li>{text}{children}</li></ol>"
            )
        elif kind == "quote":
            out = f'<blockquote id="{bid}" class="">{text}{children}</blockquote>'
        elif kind == "divider":
            out = f'<hr id="{bid}"/>'
        else:
            # Millor aturar-se que publicar una pàgina incompleta.
            raise RuntimeError(
                f"Tipus de bloc no admès: {kind}. "
                "Cal adaptar scripts/sync_notion.py abans de publicar."
            )
        result.append(f'<div style="display:contents" dir="auto">{out}</div>')
    return "".join(result)


# Tot el que hi ha entre l'obertura de page-body i el </div></article> final.
BODY_RE = re.compile(r'(<div class="page-body">)(.*)(</div></article>)', re.S)


def main():
    token = os.environ.get("NOTION_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Falta la variable d'entorn NOTION_TOKEN.")

    blocks = get_children(PAGE_ID, token)
    if not blocks:
        raise RuntimeError("La pàgina no té blocs; no es modificarà el web.")
    body = render_blocks(blocks, token)

    original = INDEX.read_text(encoding="utf-8")
    if original.count("</article>") != 1 or not BODY_RE.search(original):
        raise RuntimeError(
            "No s'ha trobat l'estructura esperada a index.html "
            '(<div class="page-body"> ... </div></article>); no es modifica.'
        )
    updated = BODY_RE.sub(lambda m: m.group(1) + body + m.group(3), original, count=1)

    if updated == original:
        print("Cap canvi: index.html ja està al dia.")
    else:
        INDEX.write_text(updated, encoding="utf-8")
        print("index.html actualitzat des de Notion.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
