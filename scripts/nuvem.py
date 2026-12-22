#!/usr/bin/env python3
"""Painel na web (Firestore do Horômetro): ver e comandar o painel local pelo celular.

Ida: a resposta de cada rota GET do painel local (a mesma que a tela local lê) vai para
`painel/<uid>/dados/<seção>` (seção = rota sem barras, ex.: /api/bug/chat/12 -> api_bug_chat_12), só quando muda.
Só o dono, logado no site (as mesmas telas de scripts/*.html, com web/shim.js), lê.
Volta: o site grava pedidos em `ctl/<uid>/fila/<sha256 da chave>` (só o dono escreve); o painel local lê esse
documento (o caminho secreto é o hash da chave), executa os pedidos permitidos pelas mesmas rotas do painel e
devolve o resultado na seção `res`. A escrita usa a mesma chave do Horômetro (o banco guarda só o hash dela).
Desligado por padrão: ligue com PAINEL_NUVEM=1 na aba Configurações.
"""
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request

import horometro

SECAO_OK = re.compile(r"(api_[a-z0-9_]{1,80}|res|vivo)")
VALIDADE_PEDIDO = 600  # segundos: pedido mais velho que isso não roda (o PC pode ter ficado desligado)
MAX_JSON = 200_000  # o mesmo limite das regras do Firestore
ESTADO = os.path.join(horometro.RUNS, "nuvem.json")  # hashes já enviados e pedidos já executados (sobrevive a reinício)


def _estado():
    try:
        return json.load(open(ESTADO, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _salvar(est):
    os.makedirs(horometro.RUNS, exist_ok=True)
    json.dump(est, open(ESTADO, "w", encoding="utf-8"))


_ultimo = _estado().get("hash", {})  # seção -> hash do que já foi enviado (só reenvia o que mudou)


def secao_de(path):
    """Nome da seção de uma rota GET (igual ao de web/shim.js): /api/bug/chat/12 -> api_bug_chat_12."""
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]", "_", path.lower())).strip("_")


def ligado(env):
    return str(env.get("PAINEL_NUVEM", "")).strip() == "1" and bool(horometro.load_conf())


def _url(c, secao):
    return (f"https://firestore.googleapis.com/v1/projects/{c['projectId']}/databases/(default)"
            f"/documents/painel/{c['uid']}/dados/{secao}?key={c['apiKey']}")


def enviar_secao(secao, dados):
    """Grava uma seção. Levanta RuntimeError com a causa em português."""
    c = horometro.load_conf()
    if not c:
        raise RuntimeError("conexão com o Horômetro ainda não configurada")
    if not SECAO_OK.fullmatch(secao):
        raise RuntimeError("seção desconhecida")
    texto = json.dumps(dados, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    if len(texto) > MAX_JSON:
        raise RuntimeError(f"a seção {secao} passou do limite de tamanho")
    h = hashlib.sha256(texto.encode()).hexdigest()
    if _ultimo.get(secao) == h:
        return False
    body = {"fields": {"chave": {"stringValue": c["chave"]}, "em": {"stringValue": time.strftime("%Y-%m-%dT%H:%M:%S%z")},
                       "json": {"stringValue": texto}}}
    req = urllib.request.Request(_url(c, secao), data=json.dumps(body).encode(), method="PATCH", headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=30).read()
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise RuntimeError("o banco recusou a chave: gere uma nova conexão no Horômetro ou publique as regras novas") from None
        raise RuntimeError(f"o banco respondeu {e.code}") from None
    _ultimo[secao] = h
    est = _estado()
    est["hash"] = _ultimo
    _salvar(est)
    return True


def sincronizar(secoes):
    """Envia só o que mudou. Falha de uma seção não impede as outras. Devolve {seção: 'enviado'|'igual'|erro}."""
    out = {}
    for nome, dados in secoes.items():
        try:
            out[nome] = "enviado" if enviar_secao(nome, dados) else "igual"
        except Exception as e:  # noqa: BLE001
            out[nome] = str(e)
    return out


# ---------- pedidos vindos do site ----------

def _fila_url(c):
    h = hashlib.sha256(c["chave"].encode()).hexdigest()
    return (f"https://firestore.googleapis.com/v1/projects/{c['projectId']}/databases/(default)"
            f"/documents/ctl/{c['uid']}/fila/{h}?key={c['apiKey']}")


def ler_fila():
    """{'visto': ms da última vez que o site esteve aberto, 'itens': {id: {path, body, em}}, 'pushes': {aparelho: inscrição}}. Documento ausente = vazio."""
    c = horometro.load_conf()
    try:
        d = json.load(urllib.request.urlopen(_fila_url(c), timeout=20))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"visto": 0, "itens": {}, "pushes": {}}
        raise RuntimeError(f"o banco respondeu {e.code} ao ler a fila") from None
    f = d.get("fields", {})
    itens = {}
    for k, v in (f.get("itens", {}).get("mapValue", {}).get("fields", {})).items():
        m = v.get("mapValue", {}).get("fields", {})
        itens[k] = {n: m.get(n, {}).get("stringValue", "") for n in ("m", "path", "body", "em", "otp")}
    pushes = {}
    for k, v in (f.get("pushes", {}).get("mapValue", {}).get("fields", {})).items():
        try:
            pushes[k] = json.loads(v.get("stringValue", ""))
        except ValueError:
            pass
    return {"visto": int(f.get("visto", {}).get("stringValue") or 0), "itens": itens, "pushes": pushes}


def pendentes(fila):
    """Pedidos ainda não executados (ids guardados em disco, para nunca repetir uma aprovação)."""
    feitos = set(_estado().get("feitos", []))
    return [(k, v) for k, v in sorted(fila["itens"].items(), key=lambda kv: kv[1].get("em", "")) if k not in feitos]


def marcar_feitos(ids):
    est = _estado()
    est["feitos"] = (est.get("feitos", []) + list(ids))[-300:]
    _salvar(est)


def expirado(item, agora=None):
    try:
        return (agora or time.time()) - int(item.get("em") or 0) / 1000 > VALIDADE_PEDIDO
    except ValueError:
        return True


_res = {}


def gravar_resultados(novos):
    """Junta os resultados novos aos últimos 40 e envia a seção `res` (o site apaga o pedido ao ver o resultado)."""
    _res.update(novos)
    for k in sorted(_res, key=lambda k: _res[k].get("em", ""))[:-40]:
        _res.pop(k)
    _ultimo.pop("res", None)  # sempre grava: o resultado é o que o site espera
    enviar_secao("res", _res)
