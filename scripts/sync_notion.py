import html
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

PAGE_ID = "a79fdfa7-8765-4f82-a5fd-b159b3263c28"
TOKEN = os.environ["NOTION_TOKEN"]
INDEX = Path("index.html")

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Notion-Version": "2022-06-28",
}


def get_children(block_id):
    blocks = []
    cursor = None

    while True:
        params = {"page_size": 100}
        if cursor:
            params["start_cursor"] = cursor

        url = (
            f"https://api.notion.com/v1/blocks/{block_id}/children?"
            + urllib.parse.urlencode(params)
        )
        request = urllib.request.Request(url, headers=HEADERS)

        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)

        blocks.extend(data["results"])

        if not data["has_more"]:
            return blocks

        cursor = data["next_cursor"]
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
            parsed = urllib.parse.urlparse(href)
            if parsed.scheme not in ("http", "https", "mailto"):
                raise RuntimeError(f"Enllaç amb protocol no admès: {href}")
            text = f'<a href="{html.escape(href, quote=True)}">{text}</a>'

        result.append(text)

    return "".join(result)


def render_blocks(blocks):
    result = []

    for block in blocks:
        kind = block["type"]
        data = block.get(kind, {})
        text = render_text(data.get("rich_text", []))

        children = ""
        if block.get("has_children"):
            children = render_blocks(get_children(block["id"]))

        if kind == "paragraph":
            result.append(f"<p>{text}</p>{children}")
        elif kind in ("heading_1", "heading_2", "heading_3"):
            level = kind[-1]
            result.append(f"<h{level}>{text}</h{level}>{children}")
        elif kind == "bulleted_list_item":
            result.append(f"<ul><li>{text}{children}</li></ul>")
        elif kind == "numbered_list_item":
            result.append(f"<ol><li>{text}{children}</li></ol>")
        elif kind == "divider":
            result.append("<hr/>")
        else:
            # És més segur aturar-se que publicar una pàgina incompleta.
            raise RuntimeError(
                f"Tipus de bloc no admès: {kind}. "
                "Cal adaptar el programa abans de publicar-lo."
            )

    return "\n".join(result)


def main():
    blocks = get_children(PAGE_ID)
    if not blocks:
        raise RuntimeError("La pàgina no té blocs; no es modificarà el web.")

    body = render_blocks(blocks)
    original = INDEX.read_text(encoding="utf-8")

    start_marker = '<div class="page-body">'
    end_marker = "</div></article></body></html>"

    if original.count(start_marker) != 1 or original.count(end_marker) != 1:
        raise RuntimeError(
            "No s'ha trobat l'estructura esperada d'index.html; "
            "no es modificarà el fitxer."
        )

    prefix, remainder = original.split(start_marker, 1)
    _, suffix = remainder.rsplit(end_marker, 1)

    updated = prefix + start_marker + "\n" + body + "\n" + end_marker + suffix
    INDEX.write_text(updated, encoding="utf-8")
    print("index.html generat correctament.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
