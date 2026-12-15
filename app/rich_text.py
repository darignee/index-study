"""Small allow-list HTML sanitizer for the personal notes editor.

Notes are private to their owner, but stored HTML is still cleaned before it is
rendered so a pasted script or event handler cannot run in the app.
"""

from html import escape
from html.parser import HTMLParser

ALLOWED_TAGS = {
    "p", "br", "div", "span", "strong", "b", "em", "i", "u", "s", "h1", "h2",
    "h3", "h4", "ul", "ol", "li", "a", "blockquote", "pre", "code", "hr",
    "input",
}

VOID_TAGS = {"br", "hr", "input"}

ALLOWED_CLASSES = {
    "note-check",
    "note-check-done",
    "note-checklist",
}


class _NoteSanitizer(HTMLParser):
    """Rebuild note HTML using only allowed tags and attributes.

    Data structure: ``self._open`` is a stack of the tags opened but not yet
    closed. The most recent tag must be the first one closed, which is exactly
    what a stack gives us, and it is what makes the output valid nested HTML.

    Complexity: every character is read once, so O(n) time for n characters of
    input. The stack holds at most the current nesting depth, so memory is O(d).
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._open = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag not in ALLOWED_TAGS:
            return

        rendered = []
        attributes = dict(attrs)
        if tag == "a":
            href = (attributes.get("href") or "").strip()
            if href.startswith(("http://", "https://", "mailto:")):
                rendered.append(f' href="{escape(href, quote=True)}"')
                rendered.append(' target="_blank" rel="noopener noreferrer"')
        elif tag == "input":
            if attributes.get("type", "").lower() != "checkbox":
                return
            rendered.append(' type="checkbox"')
            if "checked" in attributes:
                rendered.append(" checked")
            rendered.append(" disabled")
        elif tag in {"div", "span"}:
            classes = [
                item
                for item in (attributes.get("class") or "").split()
                if item in ALLOWED_CLASSES
            ]
            if classes:
                rendered.append(f' class="{" ".join(classes)}"')

        self.parts.append(f"<{tag}{''.join(rendered)}>")
        if tag not in VOID_TAGS:
            self._open.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag.lower() not in VOID_TAGS and self._open and self._open[-1] == tag.lower():
            self._open.pop()

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag not in ALLOWED_TAGS or tag in VOID_TAGS:
            return
        if tag in self._open:
            while self._open:
                current = self._open.pop()
                self.parts.append(f"</{current}>")
                if current == tag:
                    break

    def handle_data(self, data):
        self.parts.append(escape(data, quote=False))

    def result(self):
        while self._open:
            self.parts.append(f"</{self._open.pop()}>")
        return "".join(self.parts)


def sanitize_note_html(value: str) -> str:
    value = value or ""
    if len(value) > 200000:
        value = value[:200000]
    parser = _NoteSanitizer()
    try:
        parser.feed(value)
        parser.close()
        cleaned = parser.result()
    except Exception:
        cleaned = escape(value[:200000], quote=False)
    return cleaned.strip()
