#!/usr/bin/env python3
"""Build one page and one calendar file per evening from tools/events.json.

Usage: python3 tools/build_events.py
Writes <slug>/index.html and <slug>.ics in the site root for every event.
Shared look and behaviour live in tools/partials/ (head, player, scripts).
"""
import html
import json
import os
import urllib.parse
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
SITE = "https://agapicchants.com"


def part(name):
    with open(os.path.join(TOOLS, "partials", name), encoding="utf-8") as f:
        return f.read()


def esc(s):
    return html.escape(s, quote=True)


def ics_text(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    out, cur = [], ""
    for ch in line:
        limit = 75 if not out else 74
        if len((cur + ch).encode()) > limit:
            out.append(cur)
            cur = ch
        else:
            cur += ch
    out.append(cur)
    return "\r\n ".join(out)


def build_ics(ev, place, details):
    d = ev["date"].replace("-", "")
    start = d + "T" + ev["start"].replace(":", "") + "00"
    end = d + "T" + ev["end"].replace(":", "") + "00"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Agapic Chants//Singkreis//DE",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:" + ics_text(ev["title"]),
        "BEGIN:VTIMEZONE", "TZID:Europe/Berlin",
        "BEGIN:STANDARD", "DTSTART:19701025T030000", "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU",
        "TZOFFSETFROM:+0200", "TZOFFSETTO:+0100", "TZNAME:CET", "END:STANDARD",
        "BEGIN:DAYLIGHT", "DTSTART:19700329T020000", "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU",
        "TZOFFSETFROM:+0100", "TZOFFSETTO:+0200", "TZNAME:CEST", "END:DAYLIGHT",
        "END:VTIMEZONE",
        "BEGIN:VEVENT",
        "UID:singkreis-%s-%s@agapicchants.com" % (ev["slug"], d),
        "DTSTAMP:" + stamp,
        "DTSTART;TZID=Europe/Berlin:" + start,
        "DTEND;TZID=Europe/Berlin:" + end,
        "SUMMARY:" + ics_text(ev["title"] + " (Agapic Chants)"),
        "LOCATION:" + ics_text(place),
        "DESCRIPTION:" + ics_text(details),
        "URL:%s/%s/" % (SITE, ev["slug"]),
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(fold(l) for l in lines) + "\r\n"


def build_page(ev, cfg):
    slug = ev["slug"]
    url = "%s/%s/" % (SITE, slug)
    private = not ev.get("address")
    if private:
        place = "%s, %s (Adresse nach der Anmeldung)" % (ev["venue"], ev["city"])
    else:
        place = "%s, %s, %s %s" % (ev["venue"], ev["address"], ev["postcode"], ev["city"])
    form = cfg["formUrl"] + "?" + urllib.parse.urlencode(
        {"prefill_Abend": ev["abend"], "hide_Abend": "true"}, quote_via=urllib.parse.quote)
    details = "Gemeinsam singen mit Agapic Chants. %s. Infos und Anmeldung: %s" % (ev["timeText"], url)
    d = ev["date"].replace("-", "")
    gcal = "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode({
        "action": "TEMPLATE",
        "text": ev["title"] + " (Agapic Chants)",
        "dates": "%sT%s00/%sT%s00" % (d, ev["start"].replace(":", ""), d, ev["end"].replace(":", "")),
        "ctz": "Europe/Berlin",
        "location": place,
        "details": details,
    })
    maps = "" if private else "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(
        "%s, %s %s" % (ev["address"], ev["postcode"], ev["city"]))
    extra = " · ".join(x for x in [ev.get("money", ""), ev.get("bring", "")] if x)
    proof = ev.get("proof") or cfg.get("socialProof", "")
    desc = "%s, %s, %s. Hör rein und melde dich an." % (ev["dateText"], ev["timeText"].split(" ·")[0], place)

    head = (
        '<!DOCTYPE html>\n<html lang="de">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<title>%s · %s · Agapic Chants</title>\n' % (esc(ev["title"]), esc(ev["dateText"]))
        + '<meta name="description" content="%s">\n' % esc(desc)
        + '<meta property="og:title" content="%s mit Agapic Chants">\n' % esc(ev["title"])
        + '<meta property="og:description" content="%s">\n' % esc(desc)
        + '<meta property="og:url" content="%s">\n<meta property="og:type" content="website">\n' % url
        + '<meta property="og:image" content="%s/%s">\n' % (SITE, ev["ogImage"])
        + '<meta name="twitter:card" content="summary_large_image">\n'
        + part("head.html") + "</head>\n<body>\n"
    )

    body = ['<main class="wrap">']
    body.append('<div style="display:flex;flex-direction:column;gap:12px">\n<div class="kicker">%s</div>\n<h1>%s</h1>\n</div>'
                % (esc(ev["kicker"]), esc(ev["title"])))
    facts = ['<div><strong style="font-weight:500">%s</strong></div>' % esc(ev["dateText"]),
             '<div>%s</div>' % esc(ev["timeText"]),
             ('<div>%s</div>' % esc(place)) if private else
             '<div>%s, %s, %s %s</div>' % (esc(ev["venue"]), esc(ev["address"]), esc(ev["postcode"]), esc(ev["city"]))]
    if extra:
        facts.append('<div style="font-size:18px;color:#6f5f4a;margin-top:4px">%s</div>' % esc(extra))
    body.append('<div class="facts">\n%s\n</div>' % "\n".join(facts))
    body.append(
        '<div class="btns">\n'
        '<a class="btn primary" href="%s" target="_blank" rel="noopener">Jetzt anmelden</a>\n'
        '<div class="small" style="margin-top:-4px">Dauert eine Minute. Bezahlt wird am Abend.</div>\n'
        '<a id="primary" class="btn secondary" href="/%s.ics">In meinen Kalender eintragen</a>\n'
        '<a id="google" class="btn secondary" href="%s" target="_blank" rel="noopener">Google Kalender</a>\n'
        '<div id="hint" class="small">Andere Kalender (Outlook, Thunderbird …): <a href="/%s.ics" download>Kalenderdatei herunterladen</a></div>\n'
        '</div>' % (esc(form), slug, esc(gcal), slug))
    body.append(part("player.html"))
    if proof:
        body.append('<p style="font-style:italic;color:#6f5f4a;text-align:center;margin:0">%s</p>' % esc(proof))
    for p in ev["intro"]:
        body.append("<p>%s</p>" % esc(p))
    quote = ev.get("quote", cfg.get("quote"))
    if quote:
        body.append('<blockquote style="margin:0;padding:4px 0 4px 18px;border-left:2px solid #cf6038;font-size:19px;line-height:1.66;color:#4a3b2b;font-style:italic">%s<div style="font-style:normal;font-size:16px;color:#6f5f4a;margin-top:8px">Nathan Vanderpool</div></blockquote>' % esc(quote))
    body.append('<picture><source srcset="/images/singkreis-wohnzimmer.webp" type="image/webp"><img src="/images/singkreis-wohnzimmer.jpg" alt="Viele Menschen sitzen in einem warm beleuchteten Wohnzimmer im Kreis und singen zusammen" loading="lazy" width="1100" height="825" style="width:100%;height:auto;display:block;border-radius:2px"></picture>')
    way = ['<div><strong style="font-weight:500">So findest du hin</strong></div>']
    if ev.get("directions"):
        way.append("<div>%s</div>" % esc(ev["directions"]))
    if not private:
        way.append('<div><a href="%s" target="_blank" rel="noopener">Route in Google Maps öffnen →</a></div>' % esc(maps))
    body.append('<div class="facts" style="font-size:18px">\n%s\n</div>' % "\n".join(way))
    body.append('<div class="small" style="display:flex;flex-direction:column;gap:6px">\n'
                '<a href="https://chantbook.org" target="_blank" rel="noopener">Mehr Chants im Chantbook →</a>\n'
                '<a href="/">Mehr über Agapic Chants →</a>\n</div>')
    body.append("</main>")

    scripts = part("scripts.html").replace("{{slug}}", slug)
    page = head + "\n\n".join(body) + scripts + "</body>\n</html>\n"
    return page, build_ics(ev, place, details)


def main():
    with open(os.path.join(TOOLS, "events.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    for ev in cfg["events"]:
        page, ics = build_page(ev, cfg)
        os.makedirs(os.path.join(ROOT, ev["slug"]), exist_ok=True)
        with open(os.path.join(ROOT, ev["slug"], "index.html"), "w", encoding="utf-8") as f:
            f.write(page)
        with open(os.path.join(ROOT, ev["slug"] + ".ics"), "w", encoding="utf-8", newline="") as f:
            f.write(ics)
        print("built", ev["slug"])


if __name__ == "__main__":
    main()
