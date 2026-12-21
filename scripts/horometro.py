#!/usr/bin/env python3
"""Integração com o Horômetro (https://carlos-alexandre-leutz.github.io/pontoeletronico/).

Monta o texto do dia a partir do Azure Boards (iniciei / continuei / fechei) e dos PRs aprovados,
e deixa o texto PENDENTE na caixa de entrada do Horômetro (a chave só consegue criar pendentes;
você aceita o texto no site).

Conexão: no site, "Conectar IA" > "Gerar conexão", e cole o prompt inteiro em
~/.config/ftd-automacoes/horometro-prompt.txt (ou só o bloco JSON em horometro.json).

Uso:  horometro.py texto [AAAA-MM-DD]     mostra o texto do dia
      horometro.py enviar [AAAA-MM-DD]    envia o texto do dia (pendente no site)
      horometro.py auto                   envia os dias úteis recentes que faltam (roda ao ligar o PC)
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import agenda  # noqa: E402
import azdo  # noqa: E402
import notify  # noqa: E402

CONF_DIR = os.path.expanduser("~/.config/ftd-automacoes")
RUNS = os.path.join(HERE, "..", "runs")


def load_conf():
    """Lê projectId, apiKey, uid e chave. Devolve None se a conexão ainda não foi guardada."""
    try:
        return json.load(open(os.path.join(CONF_DIR, "horometro.json"), encoding="utf-8"))
    except (OSError, ValueError):
        pass
    try:
        txt = open(os.path.join(CONF_DIR, "horometro-prompt.txt"), encoding="utf-8").read()
        m = re.search(r"\{[^{}]*\"projectId\"[^{}]*\}", txt, re.S)
        conf = json.loads(m.group(0)) if m else None
        return conf if conf and all(conf.get(k) for k in ("projectId", "apiKey", "uid", "chave")) else None
    except (OSError, ValueError):
        return None


def prs_do_dia(day):
    """PRs que aprovei ou comentei no dia (pelo registro de eventos do painel)."""
    out = []
    try:
        for line in open(os.path.join(RUNS, "events.jsonl"), encoding="utf-8"):
            e = json.loads(line)
            if e["ts"].startswith(day) and e["kind"] in ("approved", "commented") and e.get("pr") and e["pr"] not in out:
                out.append(e["pr"])
    except (OSError, ValueError):
        pass
    return out


def titulo(t):
    return re.sub(r"\s+", " ", re.sub(r"\[TEC[^\]]*\]\s*", "", t["title"])).strip()


def montar(day):
    """Texto do dia: Iniciei / Continuei / Fechei (tarefas) e Revisei (PRs)."""
    a = azdo.day_activity(day)
    rot = lambda t: {"Bug": "Bug", "Product Backlog Item": "PBI"}.get(t.get("pai"), "item")  # noqa: E731
    item = lambda t: f"{titulo(t)}" + (f" ({rot(t)} {t['pbi']})" if t.get("pbi") else "")  # noqa: E731
    partes = []
    if a["iniciei"]:
        partes.append("Iniciei: " + "; ".join(map(item, a["iniciei"])) + ".")
    if a["continuei"]:
        partes.append("Continuei: " + "; ".join(map(item, a["continuei"])) + ".")
    if a["fechei"]:
        partes.append("Fechei: " + "; ".join(item(t) + (" (iniciada e fechada no dia)" if t.get("inicieiTambem") else "") for t in a["fechei"]) + ".")
    try:
        reunioes = agenda.meetings(day, azdo.ENV.get("AGENDA_ICS_URL"))
    except Exception:  # noqa: BLE001 - agenda fora do ar não impede o resto
        reunioes = []
    if reunioes:
        partes.append("Reuniões: " + "; ".join(f"{m['titulo']} ({m['inicio']}–{m['fim']})" for m in reunioes) + ".")
    try:
        import entrega
        feitos = entrega.frases_do_dia(day)
    except Exception:  # noqa: BLE001 - a entrega automática não pode atrapalhar o texto do dia
        feitos = []
    if feitos:
        partes.append("; ".join(feitos) + ".")
    prs = prs_do_dia(day)
    if prs:
        partes.append(("Revisei os PRs " if len(prs) > 1 else "Revisei o PR ") + ", ".join(prs) + ".")
    return {"day": day, "text": " ".join(partes)[:2000], "counts": {k: len(v) for k, v in a.items()}, "prs": prs, "reunioes": len(reunioes)}


def enviar(day, text):
    """Deixa o texto pendente no Horômetro. Levanta RuntimeError com a causa em português."""
    c = load_conf()
    if not c:
        raise RuntimeError("conexão com o Horômetro ainda não configurada")
    text = (text or "").strip()
    if not text:
        raise RuntimeError("o texto do dia está vazio")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day or ""):
        raise RuntimeError("data inválida")
    url = (f"https://firestore.googleapis.com/v1/projects/{c['projectId']}/databases/(default)/documents/users/{c['uid']}/entrada?key={c['apiKey']}")
    body = {"fields": {"chave": {"stringValue": c["chave"]}, "data": {"stringValue": day}, "descricao": {"stringValue": text[:2000]}}}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=30).read()
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise RuntimeError("o Horômetro recusou a chave: gere uma nova conexão no site (a antiga foi substituída)") from None
        raise RuntimeError(f"o Horômetro respondeu {e.code}") from None


SENT = os.path.join(RUNS, "horometro.json")


def dia_anterior(hoje=None):
    """Último dia útil antes de `hoje` (AAAA-MM-DD)."""
    from datetime import date, timedelta
    d = date.fromisoformat(hoje) if hoje else date.today()
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


def enviados():
    try:
        return json.load(open(SENT, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def auto(hoje=None):
    """Ao ligar o PC: envia o texto do último dia útil (ontem; na segunda, a sexta) se ainda não foi enviado."""
    from datetime import date, timedelta
    if not load_conf():
        return
    done, hoje = enviados(), date.fromisoformat(hoje) if hoje else date.today()
    novos = []
    for back in range(1, 4):
        d = hoje - timedelta(days=back)
        day = d.isoformat()
        if d.weekday() >= 5:
            continue  # fim de semana: olha o dia útil anterior
        if day in done:
            break
        r = montar(day)
        if not r["text"]:
            done[day] = "vazio"
            break
        try:
            enviar(day, r["text"])
        except Exception as e:  # noqa: BLE001 - sem rede ou chave inválida: tenta de novo na próxima execução
            print(f"{day}: {e}", file=sys.stderr)
            break
        done[day] = "enviado"
        novos.append(day)
        break
    json.dump(done, open(SENT, "w", encoding="utf-8"))
    if novos:
        notify.send("Horômetro atualizado", f"Texto de {', '.join(d[8:] + '/' + d[5:7] for d in novos)} enviado. Aceite no Horômetro.", "aprovado")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    day = sys.argv[2] if len(sys.argv) > 2 else time.strftime("%Y-%m-%d")
    if cmd == "texto":
        print(montar(day)["text"] or "(nada para registrar)")
    elif cmd == "auto":
        auto()
    elif cmd == "enviar":
        enviar(day, montar(day)["text"])
        print("enviado: aceite o texto no Horômetro")
    else:
        sys.exit(__doc__)
