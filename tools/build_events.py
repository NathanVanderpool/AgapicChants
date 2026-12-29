#!/usr/bin/env python3
"""Build one page and one calendar file per evening from tools/events.json.

Usage: python3 tools/build_events.py
Writes <slug>/index.html and <slug>.ics in the site root for every event.
Shared look and behaviour live in tools/partials/ (head, player, scripts).
Also writes the tour pages (/tour/ in English, /termine/ in German) and the
"next evening" line on the homepage, between the NEXT-EVENING markers.
Evenings disappear from those lists by themselves the day after they happen.
"""
import html
import json
import os
import subprocess
import sys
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

    body = ['<main class="wrap">', '<div style="margin:-20px 0 -12px;text-align:right"><!--LANG--><!--/LANG--></div>']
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
                '<a href="/termine/">Alle Termine der Tour →</a>\n'
                '<a href="https://chantbook.org/de/" target="_blank" rel="noopener">Mehr Chants im Chantbook →</a>\n'
                '<a href="/de/">Mehr über Agapic Chants →</a>\n</div>')
    body.append("</main>")

    scripts = part("scripts.html").replace("{{slug}}", slug)
    page = head + "\n\n".join(body) + scripts + "</body>\n</html>\n"
    return page, build_ics(ev, place, details)


TOUR = {
    "en": {
        "path": "tour", "other": '<a href="/termine/" lang="de" hreflang="de">Deutsch</a>',
        "title": "Spring Tour 2027", "kicker": "Agapic Chants",
        "desc": "Evenings of singing together with Nathan Vanderpool, January to March 2027. All dates and sign-up links.",
        "intro": ["We sing together: simple chants you can join in on after a few rounds. You don't have to be able to sing, and there's nothing to prepare. If you like, stay afterwards and spend some time together."],
        "days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "private": "address after you sign up", "more": "Details and sign-up",
        "note": "The sign-up form is in German. If you need a hand, <a href=\"https://wa.me/4917654622093\">write to me on WhatsApp</a>.",
        "empty": "There are no evenings on the calendar right now.",
        "soon": "Details to follow",
        "next": "More evenings in March are still being planned. I'll add them here as soon as they're set.",
        "close": "Nothing near you?",
        "links": [("/host-a-chant.html", "Host an evening"), ("https://airtable.com/appIhsyHzVsNDtbJG/pagSePJRCTdVUx2Lr/form", "Get new dates by email"), ("https://chantbook.org", "Learn the chants in the Chantbook"), ("/", "More about Agapic Chants")],
    },
    "de": {
        "path": "termine", "other": '<a href="/tour/" lang="en" hreflang="en">English</a>',
        "title": "Frühlingstour 2027", "kicker": "Agapic Chants",
        "desc": "Singkreise mit Nathan Vanderpool, Januar bis März 2027. Alle Termine und Anmeldung.",
        "intro": ["Wir singen zusammen: einfache Chants, die man nach ein paar Runden mitsingen kann. Du musst nicht singen können und nichts vorbereiten. Wer mag, bleibt danach noch zum Zusammensein."],
        "days": ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"],
        "months": ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.", "Dez."],
        "private": "Adresse nach der Anmeldung", "more": "Infos und Anmeldung", "note": "",
        "empty": "Gerade stehen keine Abende fest.",
        "soon": "Details folgen",
        "next": "Weitere Abende im März sind noch in Planung. Sie kommen hier dazu, sobald sie feststehen.",
        "close": "Nichts in deiner Nähe?",
        "links": [("/de/host-a-chant.html", "Einen Singkreis ausrichten"), ("https://airtable.com/appIhsyHzVsNDtbJG/pagSePJRCTdVUx2Lr/form", "Neue Termine per E-Mail bekommen"), ("https://chantbook.org/de/", "Die Chants im Chantbook lernen"), ("/de/", "Mehr über Agapic Chants")],
    },
}

TOUR_CSS = """<style>
.top{display:flex;justify-content:space-between;align-items:baseline;gap:16px}
.top .lang{font-size:16px}
.dates{list-style:none;margin:0;padding:0;border-bottom:1px solid #d8c6a6}
.dates a,.dates .row{display:flex;align-items:center;gap:22px;padding:16px 0;border-top:1px solid #d8c6a6;color:inherit}
.dates a:hover,.dates a:focus-visible{background:#fbf6ec}
.day{width:84px;flex:none;display:flex;flex-direction:column;line-height:1.05}
.day b{font-family:'Cormorant Garamond',serif;font-weight:500;font-size:38px;color:#2f2419;font-variant-numeric:lining-nums}
.day span{font-size:14px;letter-spacing:.1em;text-transform:uppercase;color:#7d6a51}
.what{flex:1;display:flex;flex-direction:column;gap:2px;min-width:0}
.city{font-size:22px;color:#2f2419;line-height:1.25}
.venue{font-size:17px;color:#6f5f4a;font-style:italic;line-height:1.35}
.go{font-size:16px;color:#b04c35;margin-top:4px}
.soon{font-size:16px;color:#6f5f4a;margin-top:4px}
.links{display:flex;flex-direction:column;gap:8px;font-size:18px}
h2{margin:0;font-family:'Cormorant Garamond',serif;font-weight:500;font-size:28px;line-height:1.2}
</style>
"""

# Hides evenings from the day after they happen (Berlin time).
TODAY_JS = "new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Berlin'}).format(new Date())"


def all_evenings(cfg):
    """Evenings with a page, plus announced ones whose date has no page yet."""
    taken = {ev["date"] for ev in cfg["events"]}
    return cfg["events"] + [ev for ev in cfg.get("announced", []) if ev["date"] not in taken]


def show_time(start, lang):
    if lang == "de":
        return start + " Uhr"
    h, m = map(int, start.split(":"))
    return "%d:%02d %s" % (h % 12 or 12, m, "pm" if h >= 12 else "am")


def build_tour(cfg, lang):
    t = TOUR[lang]
    url = "%s/%s/" % (SITE, t["path"])
    rows = []
    for ev in sorted(all_evenings(cfg), key=lambda e: e["date"]):
        d = datetime.strptime(ev["date"], "%Y-%m-%d")
        if "slug" not in ev:
            en = lang == "en"
            rows.append(
                '<li data-date="%s"><div class="row"><span class="day"><b>%d</b><span>%s · %s</span></span>'
                '<span class="what"><span class="city">%s</span><span class="venue">%s</span>'
                '<span class="soon">%s</span></span></div></li>'
                % (ev["date"], d.day, t["days"][d.weekday()], t["months"][d.month - 1],
                   esc(ev["cityEn"] if en else ev["city"]), esc(ev["textEn"] if en else ev["text"]), t["soon"]))
            continue
        en = lang == "en"
        venue = (ev.get("venueEn", ev["venue"]) if en else ev["venue"]) + ("" if ev.get("address") else ", " + t["private"])
        rows.append(
            '<li data-date="%s"><a href="%s/%s/"><span class="day"><b>%d</b><span>%s · %s</span></span>'
            '<span class="what"><span class="city">%s</span><span class="venue">%s · %s</span>'
            '<span class="go">%s →</span></span></a></li>'
            % (ev["date"], "/en" if en else "", ev["slug"], d.day, t["days"][d.weekday()], t["months"][d.month - 1],
               esc(ev.get("cityEn", ev["city"]) if en else ev["city"]), show_time(ev["start"], lang), esc(venue), t["more"]))
    links = "\n".join('<a href="%s">%s →</a>' % (h, l) for h, l in t["links"])
    return (
        '<!DOCTYPE html>\n<html lang="%s">\n<head>\n<meta charset="utf-8">\n' % lang
        + '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        + '<title>%s · Agapic Chants</title>\n<meta name="description" content="%s">\n' % (t["title"], t["desc"])
        + '<link rel="canonical" href="%s">\n' % url
        + '<link rel="alternate" hreflang="en" href="%s/tour/">\n<link rel="alternate" hreflang="de" href="%s/termine/">\n' % (SITE, SITE)
        + '<meta property="og:title" content="%s · Agapic Chants">\n<meta property="og:description" content="%s">\n' % (t["title"], t["desc"])
        + '<meta property="og:url" content="%s">\n<meta property="og:type" content="website">\n' % url
        + part("head.html") + TOUR_CSS + '</head>\n<body>\n<main class="wrap">\n'
        + '<div style="display:flex;flex-direction:column;gap:12px">\n<div class="top"><a class="kicker" href="%s">%s</a><span class="lang">%s</span></div>\n<h1>%s</h1>\n</div>\n'
        % ("/de/" if lang == "de" else "/", t["kicker"], t["other"], t["title"])
        + "\n".join("<p>%s</p>" % x for x in t["intro"])
        + '\n<ul class="dates" id="dates">\n%s\n</ul>\n' % "\n".join(rows)
        + '<p id="empty" hidden>%s</p>\n' % t["empty"]
        + '<p>%s</p>\n' % t["next"]
        + ('<p style="font-size:17px;color:#6f5f4a">%s</p>\n' % t["note"] if t["note"] else "")
        + '<div class="links">\n<h2>%s</h2>\n%s\n</div>\n</main>\n' % (t["close"], links)
        + "<script>\n(function(){var today=%s,left=0;\n" % TODAY_JS
        + "document.querySelectorAll('#dates li').forEach(function(li){if(li.dataset.date<today)li.remove();else left++;});\n"
        + "if(!left){document.getElementById('dates').remove();document.getElementById('empty').hidden=false;}})();\n</script>\n</body>\n</html>\n")


def update_homepage(cfg):
    path = os.path.join(ROOT, "index.html")
    with open(path, encoding="utf-8") as f:
        s = f.read()
    a, b = "<!-- NEXT-EVENING -->", "<!-- /NEXT-EVENING -->"
    items = []
    for ev in sorted(all_evenings(cfg), key=lambda e: e["date"]):
        d = datetime.strptime(ev["date"], "%Y-%m-%d")
        en, de = TOUR["en"], TOUR["de"]
        items.append([ev["date"],
                      "Next evening: %s, %s %s %d. " % (ev.get("cityEn", ev["city"]), en["days"][d.weekday()], en["months"][d.month - 1], d.day),
                      "Nächster Singkreis: %s, %s, %d. %s · " % (ev["city"], de["days"][d.weekday()], d.day, de["months"][d.month - 1])])
    block = (a + '\n<p style="margin:-14px 0 0;font-size:18px;line-height:1.5;color:#6f5f4a"><span id="nextEvening"></span><a href="/tour/">Spring tour dates →</a></p>\n'
             + "<script>(function(){var t=%s,n=%s.filter(function(e){return e[0]>=t})[0];" % (TODAY_JS, json.dumps(items, ensure_ascii=False))
             + "if(n)document.getElementById('nextEvening').textContent=n[document.documentElement.lang==='de'?2:1];})();</script>\n" + b)
    i, j = s.index(a), s.index(b) + len(b)
    with open(path, "w", encoding="utf-8") as f:
        f.write(s[:i] + block + s[j:])
def build_share(ev, cfg):
    """Unlisted /<slug>/teilen/ page for hosts: image download plus ready-to-paste texts."""
    slug = ev["slug"]
    url = "%s/%s/" % (SITE, slug)
    private = not ev.get("address")
    where = ("%s, %s" % (ev["venue"], ev["city"])) if private else \
        "%s, %s, %s %s" % (ev["venue"], ev["address"], ev["postcode"], ev["city"])
    when = "%s, %s" % (ev["dateText"], ev["timeText"].split(" ·")[0])
    money = ev.get("money", "")
    first = ev["intro"][0] if ev.get("intro") else ""
    time_only = ev["timeText"].split(" ·")[0]
    where_line = where + (" (Adresse nach der Anmeldung)" if private else "")
    singen = ("Wir singen zwei Stunden zusammen: einfache Chants, die man nach ein paar Runden mitsingen kann. "
              "Du musst nicht singen können und nichts vorbereiten. Wer mag, bleibt danach noch zum Zusammensein.")
    bring = "Bring gern Freundinnen und Freunde mit. Lass uns gemeinsam Musik machen und unsere Herzen weit aufmachen"
    platz = "Der Platz ist begrenzt, bitte melde dich vorher an." if private else ""
    msg = "\n".join([
        "🎶 Save the Date: Agapic Chants %s" % ev["title"],
        "",
        "📅 %s" % ev["dateText"],
        "🕔 %s" % time_only,
        "📍 %s" % where_line,
        "",
        singen,
        "",
        bring + " ❤️",
    ] + (["", platz] if platz else []) + [
        "",
        "🗓️ Anmelden, in den Kalender eintragen und reinhören: %s" % url,
        "",
        "👉 Gern weiterleiten!",
    ])
    mail = "\n".join([
        "Save the Date: Agapic Chants %s" % ev["title"],
        "",
        ev["dateText"],
        time_only,
        where_line,
        "",
        singen,
        "",
        bring + ".",
    ] + (["", platz] if platz else []) + [
        "",
        "Anmelden, in den Kalender eintragen und reinhören: %s" % url,
        "",
        "Gern weiterleiten!",
    ])
    img = "/" + ev["ogImage"]
    fname = "Agapic-Chants-%s.jpg" % slug
    box = ('<div class="facts" style="gap:12px">\n<div><strong style="font-weight:500">%s</strong></div>\n'
           '<textarea id="%s" readonly rows="%d" style="width:100%%;box-sizing:border-box;font:inherit;font-size:16px;'
           'line-height:1.5;padding:12px;border:1px solid #d9c9b0;border-radius:4px;background:#fffaf2;color:#2b2118;resize:vertical">%s</textarea>\n'
           '<button class="btn secondary" type="button" onclick="copyText(\'%s\', this)">Text kopieren</button>\n</div>')
    page = (
        '<!DOCTYPE html>\n<html lang="de">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="robots" content="noindex">\n'
        '<title>Zum Teilen: %s · Agapic Chants</title>\n' % esc(ev["title"])
        + part("head.html") + "</head>\n<body>\n<main class=\"wrap\">\n"
        + '<div style="display:flex;flex-direction:column;gap:12px">\n<div class="kicker">Zum Weitergeben</div>\n'
        + '<h1>%s</h1>\n<div class="small">%s</div>\n</div>\n' % (esc(ev["title"]), esc(when))
        + '<p>Danke, dass du den Abend weitererzählst! Hier sind Bild und Text zum Kopieren, für Telegram, WhatsApp, Signal, E-Mail oder einen Newsletter.</p>\n'
        + '<img src="%s" alt="%s" style="width:100%%;height:auto;display:block;border-radius:2px">\n' % (esc(img), esc(ev["title"]))
        + '<div class="btns"><a class="btn primary" href="%s" download="%s">Bild herunterladen</a></div>\n' % (esc(img), esc(fname))
        + box % ("Für Messenger", "msg", max(msg.count("\n") + 3, len(msg) // 30), esc(msg), "msg") + "\n"
        + box % ("Für E-Mail oder Newsletter", "mail", max(mail.count("\n") + 3, len(mail) // 30), esc(mail), "mail") + "\n"
        + '<div class="small">Link zum Abend: <a href="%s">%s</a></div>\n' % (url, url.replace("https://", ""))
        + "</main>\n<script>\nfunction copyText(id, btn){var t=document.getElementById(id);"
        "var done=function(){var o=btn.textContent;btn.textContent='Kopiert ✓';setTimeout(function(){btn.textContent=o},1800)};"
        "if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t.value).then(done,function(){t.select();document.execCommand('copy');done()})}"
        "else{t.select();document.execCommand('copy');done()}}\n</script>\n</body>\n</html>\n"
    )
    return page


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
        os.makedirs(os.path.join(ROOT, ev["slug"], "teilen"), exist_ok=True)
        with open(os.path.join(ROOT, ev["slug"], "teilen", "index.html"), "w", encoding="utf-8") as f:
            f.write(build_share(ev, cfg))
        print("built", ev["slug"])
    for lang in TOUR:
        out = os.path.join(ROOT, TOUR[lang]["path"])
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
            f.write(build_tour(cfg, lang))
        print("built", TOUR[lang]["path"])
    update_homepage(cfg)
    # English and German always go together: rebuild every mirror page.
    if subprocess.call([sys.executable, os.path.join(TOOLS, "i18n", "mirror.py")]):
        sys.exit("The German pages are built, but some English text is missing. Add it to tools/i18n/phrases.json and run this again.")


if __name__ == "__main__":
    main()
