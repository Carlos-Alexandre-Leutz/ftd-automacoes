#!/usr/bin/env python3
"""IA no Teams: resumo de conversa, sugestão de resposta e resumo de reunião, via Claude Code local.

Nunca envia nada ao Teams: só devolve texto para você editar. O contexto vem da extensão, só quando você clica.
Nada é gravado, exceto os blocos de legenda das reuniões em runs/meetings/ (local, fora do git).
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import azdo  # noqa: E402

MEET_DIR = os.path.join(HERE, "..", "runs", "meetings")
MAX_MSGS, MAX_CHARS = 40, 12000

SCHEMAS = {
    "resumo": {"type": "object", "required": ["resumo", "decisoes", "pendencias", "para_mim"], "properties": {
        "resumo": {"type": "string"}, "decisoes": {"type": "array", "items": {"type": "string"}},
        "pendencias": {"type": "array", "items": {"type": "string"}}, "para_mim": {"type": "array", "items": {"type": "string"}}}},
    "resposta": {"type": "object", "required": ["resposta"], "properties": {"resposta": {"type": "string"}}},
    "reuniao": {"type": "object", "required": ["resumo", "decisoes", "acoes"], "properties": {
        "resumo": {"type": "string"}, "decisoes": {"type": "array", "items": {"type": "string"}},
        "acoes": {"type": "array", "items": {"type": "string"}}}},
}

PROMPTS = {
    "resumo": "Você é meu assistente. Abaixo está uma conversa do Teams. Em português, curto e objetivo: faça um resumo "
              "(2 a 4 frases), liste decisões, pendências e, principalmente, o que é para EU ({eu}) fazer. "
              "Se nada sobrar para mim, deixe 'para_mim' vazio. Não invente nada que não esteja na conversa.",
    "resposta": "Você é meu assistente. Abaixo está uma conversa do Teams. Escreva a resposta que EU ({eu}) enviaria à "
                "última pergunta/pedido feito a mim, em português, no tom da conversa, curta e direta. Se faltar informação, "
                "escreva a resposta com [entre colchetes] o que eu preciso completar. Não invente fatos. {dica}",
    "reuniao": "Abaixo estão as legendas de uma reunião do Teams (trecho {trecho}). Em português, curto e objetivo: resuma, "
               "liste decisões e ações (quem faz o quê; destaque o que é para MIM, {eu}). Não invente nada.",
}


def _clean(msgs):
    out = []
    for m in msgs[-MAX_MSGS:]:
        t = re.sub(r"\s+", " ", str(m.get("texto") or "")).strip()
        if t:
            out.append(f"[{str(m.get('hora') or '')[:20]}] {str(m.get('autor') or '?')[:60]}: {t[:1500]}")
    text = "\n".join(out)
    return text[-MAX_CHARS:]


def _claude(prompt, schema):
    r = subprocess.run(["claude", "-p", "--model", "sonnet", "--effort", "low", "--output-format", "json", "--json-schema", json.dumps(schema),
                        "--tools", "", "--no-session-persistence"],
                       input=prompt, capture_output=True, text=True, timeout=180, cwd=HERE)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        out = {}
    if r.returncode != 0 or out.get("is_error") or not out:
        msg = out.get("result") or r.stderr[-300:] or r.stdout[-300:]
        if "authenticate" in str(msg).lower() or out.get("api_error_status") == 401:
            msg = "Claude Code sem login: rode `claude` no terminal e faça /login. " + str(msg)
        raise RuntimeError(f"claude falhou: {msg}")
    data = out.get("structured_output") or out.get("result")
    return json.loads(data) if isinstance(data, str) else data


def _enabled():
    azdo.reload()
    if azdo.ENV.get("TEAMS_AI", "1") in ("0", "off", "nao"):
        raise RuntimeError("a IA no Teams está desligada em Configurações")


def run(modo, mensagens, dica="", chat="", trecho=""):
    _enabled()
    if modo not in ("resumo", "resposta"):
        raise RuntimeError("modo inválido")
    ctx = _clean(mensagens or [])
    if not ctx:
        raise RuntimeError("não encontrei mensagens para ler")
    eu = azdo.ENV.get("TEAMS_MY_NAME") or "o usuário"
    p = PROMPTS[modo].format(eu=eu, dica=f"Dica minha: {dica[:300]}" if dica else "")
    return _claude(f"{p}\n\nConversa: {chat[:100]}\n\n{ctx}", SCHEMAS[modo])


# --- reuniões -------------------------------------------------------------

def _mpath(mid):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", mid or ""):
        raise RuntimeError("reunião inválida")
    return os.path.join(MEET_DIR, mid + ".json")


def meeting_load(mid):
    try:
        return json.load(open(_mpath(mid), encoding="utf-8"))
    except (OSError, ValueError):
        return {"id": mid, "titulo": "", "linhas": [], "resumos": [], "resumido_ate": 0}


def _save(m):
    os.makedirs(MEET_DIR, exist_ok=True)
    json.dump(m, open(_mpath(m["id"]), "w", encoding="utf-8"), ensure_ascii=False)


def meeting_chunk(mid, titulo, linhas, final=False):
    """Guarda as legendas novas; gera resumo parcial se já passou o intervalo (ou se for o final)."""
    import time
    _enabled()
    m = meeting_load(mid)
    m["titulo"] = (titulo or m["titulo"])[:120]
    seen = {(l["hora"], l["autor"], l["texto"]) for l in m["linhas"]}
    for l in linhas or []:
        k = (str(l.get("hora") or "")[:20], str(l.get("autor") or "?")[:60], str(l.get("texto") or "")[:1500])
        if k[2].strip() and k not in seen:
            seen.add(k); m["linhas"].append({"hora": k[0], "autor": k[1], "texto": k[2]})
    m["linhas"] = m["linhas"][-3000:]
    interval = int(azdo.ENV.get("MEETING_SUMMARY_MINUTES") or 10) * 60
    last = m["resumos"][-1]["em"] if m["resumos"] else (m["linhas"] and m.get("inicio")) or 0
    m.setdefault("inicio", time.time())
    new = m["linhas"][m["resumido_ate"]:]
    if new and (final or time.time() - (m["resumos"][-1]["em"] if m["resumos"] else m["inicio"]) >= interval):
        trecho = f"{new[0]['hora']} a {new[-1]['hora']}"
        r = _claude(f"{PROMPTS['reuniao'].format(eu=azdo.ENV.get('TEAMS_MY_NAME') or 'o usuário', trecho=trecho)}\n\n{_clean(new)}", SCHEMAS["reuniao"])
        r.update({"em": time.time(), "trecho": trecho, "final": bool(final)})
        m["resumos"].append(r); m["resumido_ate"] = len(m["linhas"])
    _save(m)
    return {"linhas": len(m["linhas"]), "resumos": m["resumos"]}


def meeting_list():
    out = []
    for f in sorted(os.listdir(MEET_DIR), reverse=True) if os.path.isdir(MEET_DIR) else []:
        if f.endswith(".json"):
            m = meeting_load(f[:-5])
            out.append({"id": m["id"], "titulo": m["titulo"], "linhas": len(m["linhas"]), "resumos": m["resumos"]})
    return out[:20]
