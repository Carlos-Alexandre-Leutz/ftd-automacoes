#!/usr/bin/env python3
"""Reuniões do dia a partir de um calendário .ics (Outlook/Teams: Calendário > Publicar > link ICS).

O link vai em AGENDA_ICS_URL no ~/.config/ftd-automacoes/.env. Sem ele, devolve lista vazia.
Entende eventos únicos e repetições DAILY/WEEKLY (INTERVAL, BYDAY, UNTIL, COUNT, EXDATE); ignora
dia inteiro, cancelados e recusados.
"""
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

WIN_TZ = {"E. South America Standard Time": "America/Sao_Paulo", "Central Brazilian Standard Time": "America/Cuiaba",
          "UTC": "UTC", "Greenwich Standard Time": "UTC", "SA Eastern Standard Time": "America/Fortaleza"}
DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def prop(line):
    head, _, val = line.partition(":")
    name, *params = head.split(";")
    return name.upper(), dict(p.split("=", 1) for p in params if "=" in p), val


def parse_dt(val, params):
    """Devolve datetime com fuso local, ou None se for evento de dia inteiro."""
    if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", val):
        return None
    dt = datetime.strptime(val.rstrip("Z"), "%Y%m%dT%H%M%S")
    if val.endswith("Z"):
        return dt.replace(tzinfo=timezone.utc).astimezone()
    tz = params.get("TZID", "").strip('"')
    try:
        return dt.replace(tzinfo=ZoneInfo(WIN_TZ.get(tz, tz))).astimezone()
    except Exception:  # noqa: BLE001 - fuso desconhecido: assume o do computador
        return dt.astimezone()


def events(text):
    cur, out = None, []
    for line in unfold(text):
        if line == "BEGIN:VEVENT":
            cur = {"ex": []}
        elif line == "END:VEVENT" and cur is not None:
            out.append(cur); cur = None
        elif cur is not None and ":" in line:
            n, p, v = prop(line)
            if n == "DTSTART": cur["start"] = parse_dt(v, p)
            elif n == "DTEND": cur["end"] = parse_dt(v, p)
            elif n == "SUMMARY": cur["title"] = v.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").strip()
            elif n in ("DESCRIPTION", "LOCATION", "URL"): cur["texto"] = cur.get("texto", "") + " " + v.replace("\\n", " ").replace("\\,", ",")
            elif n == "UID": cur["uid"] = v
            elif n == "RECURRENCE-ID": cur["recid"] = parse_dt(v, p)
            elif n == "STATUS": cur["status"] = v.upper()
            elif n == "RRULE": cur["rrule"] = dict(x.split("=", 1) for x in v.split(";") if "=" in x)
            elif n == "EXDATE": cur["ex"] += [d for d in (parse_dt(x, p) for x in v.split(",")) if d]
            elif n == "ATTENDEE" and "PARTSTAT=DECLINED" in line.upper(): cur["declined"] = True
    return out


def occurs(ev, day):
    """Início da ocorrência do evento em `day` (date) ou None."""
    s = ev.get("start")
    if not s:
        return None
    rule = ev.get("rrule")
    if not rule:
        return s if s.date() == day else None
    if day < s.date():
        return None
    until = rule.get("UNTIL")
    if until and day > parse_dt(until if "T" in until else until + "T235959", {}).date():
        return None
    step = int(rule.get("INTERVAL", 1))
    freq = rule.get("FREQ")
    if freq == "DAILY":
        n = (day - s.date()).days
        ok = n % step == 0
    elif freq == "WEEKLY":
        by = rule.get("BYDAY", DAYS[s.weekday()]).split(",")
        weeks = ((day - timedelta(days=day.weekday())) - (s.date() - timedelta(days=s.weekday()))).days // 7
        ok = weeks % step == 0 and DAYS[day.weekday()] in [re.sub(r"[-+\d]", "", b) for b in by]
        n = weeks * len(by)
    else:
        return None  # MONTHLY/YEARLY: só a primeira ocorrência
    if not ok or (rule.get("COUNT") and n >= int(rule["COUNT"]) * (1 if freq == "DAILY" else 7)):
        return None
    occ = datetime.combine(day, s.timetz())
    return None if any(e.date() == day for e in ev["ex"]) else occ


CACHE = __file__.rsplit("/", 1)[0] + "/../runs/agenda.ics"


def fetch_ics(url, max_age=600):
    """Baixa o calendário no máximo a cada 10 min (o job roda a cada 1 min); sem rede, usa a última cópia."""
    import os
    import time
    if os.path.exists(CACHE) and time.time() - os.path.getmtime(CACHE) < max_age:
        return open(CACHE, encoding="utf-8").read()
    try:
        text = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ftd-automacoes"}), timeout=30).read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        if os.path.exists(CACHE):
            return open(CACHE, encoding="utf-8").read()
        raise
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    open(CACHE, "w", encoding="utf-8").write(text)
    os.chmod(CACHE, 0o600)
    return text


def meetings(day, url):
    """Reuniões de `day` (AAAA-MM-DD): lista de {inicio, fim, titulo}, em ordem."""
    if not url:
        return []
    text = fetch_ics(url)
    d = date.fromisoformat(day)
    out = []
    evs = events(text)
    movidas = {(e.get("uid"), e["recid"].date()) for e in evs if e.get("recid")}  # ocorrências remarcadas ou apagadas da série
    for ev in evs:
        if not ev.get("recid") and ev.get("rrule") and (ev.get("uid"), d) in movidas:
            continue
        if ev.get("status") == "CANCELLED" or ev.get("declined") or not ev.get("title") or re.match(r"(cancelad[oa]|canceled|cancelled)\s*:", ev["title"], re.I):
            continue
        occ = occurs(ev, d)
        if occ:
            dur = (ev["end"] - ev["start"]) if ev.get("end") else timedelta(0)
            link = next((u for u in re.findall(r"https?://[^\s<>\"\\]+", ev.get("texto", "")) if re.search(r"teams\.(microsoft|live)|zoom\.us|meet\.google|webex", u)), None)
            out.append({"inicio": occ.strftime("%H:%M"), "fim": (occ + dur).strftime("%H:%M"), "titulo": ev["title"], "link": link})
    out = [m for m in out if not re.search(r"almo[cç]o|lunch|intervalo", m["titulo"], re.I)]  # pausas não são reunião
    seen = set()
    return sorted((m for m in out if not ((m["inicio"], m["titulo"]) in seen or seen.add((m["inicio"], m["titulo"])))), key=lambda m: m["inicio"])


if __name__ == "__main__":
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
    import azdo
    for m in meetings(sys.argv[1] if len(sys.argv) > 1 else date.today().isoformat(), azdo.ENV.get("AGENDA_ICS_URL")):
        print(m["inicio"], m["fim"], m["titulo"])
