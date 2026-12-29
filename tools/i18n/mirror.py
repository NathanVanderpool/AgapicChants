#!/usr/bin/env python3
"""Keep the English and German versions of this site in step.

    python3 tools/i18n/mirror.py          build every mirror page
    python3 tools/i18n/mirror.py --check  build nothing, just report problems

Every page has ONE source. Its mirror is generated: never edit a generated page.
To change text: edit the source page, then add the new sentence and its
translation to tools/i18n/phrases.json, then run this script. If any text has
no translation, the script lists it and stops without writing anything.

site.json     which pages are mirrored, where to, and how links change
phrases.json  "common" and per-page translations, "js" for text inside scripts,
              "keep" for text that stays the same (names, lyrics, titles)

Translate meaning, not words: write what a native speaker would say.
"""
import json, os, re, sys, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CFG = json.load(open(os.path.join(HERE, "site.json"), encoding="utf-8"))
PH = json.load(open(os.path.join(HERE, "phrases.json"), encoding="utf-8"))
SITE = CFG["site"]
NAMES = {"en": "English", "de": "Deutsch"}
TOKEN = re.compile(r"(<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>|<[^>]+>)", re.S)
JS = re.compile(r"//[^\n]*|/\*.*?\*/|'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\"", re.S)
ATTR = re.compile(r'\b(alt|aria-label|title|placeholder)="([^"]*)"')
LANG = re.compile(r"<!--LANG-->.*?<!--/LANG-->", re.S)
HREFLANG = re.compile(r"<!--HREFLANG-->.*?<!--/HREFLANG-->\n?", re.S)


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def wordy(s):
    s = re.sub(r"\{\{.*?\}\}|&[a-z#0-9]+;", " ", s)
    return re.search(r"[^\W\d_]{2,}", s) is not None


DAYS = dict(zip("Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag".split(),
                "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()))
MONTHS = dict(zip("Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
                  "January February March April May June July August September October November December".split()))


def clock(h, m):
    h = int(h)
    return "%d:%s %s" % (h % 12 or 12, m, "pm" if h >= 12 else "am")


def to_english(s):
    """Dates, times and stock phrases inside longer German lines (evening pages)."""
    s = re.sub(r"(%s), (\d+)\. (%s) (\d{4})" % ("|".join(DAYS), "|".join(MONTHS)),
               lambda m: "%s, %s %s, %s" % (DAYS[m[1]], MONTHS[m[3]], m[2], m[4]), s)
    s = re.sub(r"(\d{1,2}):(\d\d) bis (\d{1,2}):(\d\d) Uhr", lambda m: clock(m[1], m[2]) + " to " + clock(m[3], m[4]), s)
    s = re.sub(r"(\d{1,2}):(\d\d) Uhr", lambda m: clock(m[1], m[2]), s)
    for a, b in PH.get("replace_en", []):
        s = re.sub(a, b, s)
    return re.sub(r"\b(1[3-9]|2[0-3]):(\d\d)\b", lambda m: clock(m[1], m[2]), s)


def url_of(path):
    return "/" + re.sub(r"(^|/)index\.html$", r"\1", path)


class Page:
    def __init__(self, spec):
        self.src, self.out = spec["src"], spec["out"]
        self.lang, self.to = spec.get("from", "en"), spec.get("to", "de")
        self.words = dict(PH["common"].get(self.to, {}))
        self.words.update(PH["pages"].get(self.src, {}))
        self.keep = set(PH["keep"])
        self.missing = []
        self.event = spec.get("event")

    def say(self, raw, where="text"):
        key = norm(raw)
        if key in self.words:
            lead, trail = raw[:len(raw) - len(raw.lstrip())], raw[len(raw.rstrip()):]
            return lead + self.words[key] + trail
        if self.event and self.to == "en":
            # Lines the page builder assembles from date, time, place and title.
            if key in self.event or any(re.fullmatch(p, key) for p in PH.get("assembled", [])):
                return raw.replace(raw.strip(), to_english(raw.strip()))
        if wordy(key) and key not in self.keep:
            self.missing.append((where, key))
        return raw

    def script(self, tag):
        dc = 'type="text/x-dc"' in tag[:200]

        def one(m):
            t = m.group(0)
            if t[0] == "/":
                return t
            text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda u: chr(int(u.group(1), 16)), t[1:-1])
            text = text.replace("\\'", "'").replace('\\"', '"')
            if text in PH["js"]:
                new = PH["js"][text].replace("\\", "\\\\").replace(t[0], "\\" + t[0])
                return t[0] + new + t[0]
            looks = re.search(r"[A-Za-z]{2,}[ ,.!?:].*[A-Za-z]|^ ?[A-Z][a-z]{2,}|[a-z]{2,} $", text)
            code = re.search(r"px|rgba|solid|flex|Garamond|\.json|\.html|#[0-9a-f]{3}|assets/|audio/|^[a-z-]+$|[{}=;]", text)
            if dc and looks and not code and text not in self.keep and text.strip() not in self.keep:
                self.missing.append(("script", text))
            return t
        head, body = tag[:tag.index(">") + 1], tag[tag.index(">") + 1:]
        return head + JS.sub(one, body)

    def tag(self, t):
        t = ATTR.sub(lambda m: '%s="%s"' % (m.group(1), self.say(m.group(2), m.group(1))), t)
        if re.match(r"<meta\b[^>]*(description|og:title)", t):
            t = re.sub(r'content="([^"]*)"', lambda m: 'content="%s"' % self.say(m.group(1), "meta"), t)

        def link(m):
            href = m.group(2)
            if self.event and self.to == "en" and href.startswith("https://calendar.google.com/"):
                base, query = href.replace("&amp;", "&").split("?", 1)
                q = [(k, to_english(v).replace(SITE + "/", SITE + "/en/")) for k, v in urllib.parse.parse_qsl(query)]
                href = (base + "?" + urllib.parse.urlencode(q)).replace("&", "&amp;")
            for a, b in CFG["links"].get(self.to, []):
                if href == a:
                    href = b
                    break
            return m.group(1) + href + '"'
        return re.sub(r'(\bhref=")([^"]*)"', link, t)

    def translate(self, s):
        s = LANG.sub("<!--LANG--><!--/LANG-->", HREFLANG.sub("", s))
        out = []
        for part in TOKEN.split(s):
            if part.startswith(("<!--", "<style")):
                out.append(part)
            elif part.startswith("<script"):
                out.append(self.script(part))
            elif part.startswith("<"):
                out.append(self.tag(part))
            elif part.strip():
                out.append(self.say(part))
            else:
                out.append(part)
        s = "".join(out)
        s = re.sub(r'<html\b[^>]*>', '<html lang="%s">' % self.to, s, count=1)
        for a, b in CFG.get("paths", []):
            s = re.sub(a, b, s)
        return s

    def furnish(self, s, lang):
        """Add the language switch and tell search engines about the pair."""
        pair = {self.lang: url_of(self.src), self.to: url_of(self.out)}
        bits = []
        for l in ("de", "en"):
            if l == lang:
                bits.append('<span aria-current="page" style="color:#2f2419;font-weight:500;">%s</span>' % NAMES[l])
            else:
                bits.append('<a href="%s" hreflang="%s" lang="%s">%s</a>' % (pair[l], l, l, NAMES[l]))
        nav = '<nav aria-label="%s" style="font-size:16px;letter-spacing:.04em;color:#6f5f4a;display:inline-flex;gap:8px;align-items:center;">%s</nav>' % (
            "Sprache" if lang == "de" else "Language", '<span aria-hidden="true">·</span>'.join(bits))
        s = LANG.sub(lambda m: "<!--LANG-->" + nav + "<!--/LANG-->", s)
        tags = "".join('<link rel="alternate" hreflang="%s" href="%s%s">\n' % (l, SITE, pair[l]) for l in ("en", "de"))
        s = HREFLANG.sub("", s)
        s = re.sub(r"(<meta charset=\"utf-8\">\n)", lambda m: m.group(1) + "<!--HREFLANG-->\n" + tags + "<!--/HREFLANG-->\n", s, count=1, flags=re.I)
        return re.sub(r"<html\b[^>]*>", '<html lang="%s">' % lang, s, count=1)


def event_pages():
    """Every evening in tools/events.json gets an English mirror under /en/."""
    path = os.path.join(ROOT, "tools", "events.json")
    if not os.path.exists(path):
        return []
    pages = []
    for ev in json.load(open(path, encoding="utf-8"))["events"]:
        esc = lambda s: s.replace("&", "&amp;")
        place = [ev["venue"], ev["address"], (ev["postcode"] + " " + ev["city"])] if ev["address"] else [ev["venue"], ev["city"] + " (Adresse nach der Anmeldung)"]
        lines = [ev["title"], ev["kicker"], ev["dateText"], ev["timeText"], ", ".join(place)]
        pages.append({"src": ev["slug"] + "/index.html", "out": "en/" + ev["slug"] + "/index.html",
                      "from": "de", "to": "en", "event": [norm(esc(l)) for l in lines]})
    return pages


def main():
    check = "--check" in sys.argv
    results, bad = [], 0
    pages = CFG["pages"] + event_pages()
    for spec in pages:
        p = Page(spec)
        with open(os.path.join(ROOT, p.src), encoding="utf-8") as f:
            source = f.read()
        mirror = p.furnish(p.translate(source), p.to)
        source = p.furnish(source, p.lang)
        for where, key in dict.fromkeys(p.missing):
            print("NO TRANSLATION  %s  [%s]  %s" % (p.src, where, key))
            bad += 1
        results += [(p.src, source), (p.out, mirror)]
    stale = []
    for path, text in results:
        full = os.path.join(ROOT, path)
        old = open(full, encoding="utf-8").read() if os.path.exists(full) else None
        if old != text:
            stale.append(path)
            if not check and not bad:
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8") as f:
                    f.write(text)
    if bad:
        print("\n%d texts need a translation in tools/i18n/phrases.json. Nothing was written." % bad)
        return 1
    if check and stale:
        print("Out of date, run tools/i18n/mirror.py:\n  " + "\n  ".join(stale))
        return 1
    print("%d pages in step." % len(pages) if check else "%d mirror pages built, %d files changed." % (len(pages), len(stale)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
