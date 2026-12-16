#!/usr/bin/env python3
"""Segundo fator (TOTP, o mesmo de Google/Microsoft Authenticator) para ações do site que mexem em algo.

O segredo fica só em ~/.config/ftd-automacoes/totp.json (600), nunca no Firebase. Código de 6 dígitos, 30 s, aceita 1 passo
de folga e nunca aceita o mesmo código duas vezes. Um código válido libera as ações por JANELA minutos (padrão 5).
Erros em excesso travam as tentativas por alguns minutos. Códigos de recuperação valem uma vez.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import struct
import sys
import time

ARQ = os.path.expanduser("~/.config/ftd-automacoes/totp.json")
JANELA = 300
MAX_ERROS, TRAVA = 5, 600
_erros = []  # horários dos erros recentes


def _ler():
    try:
        return json.load(open(ARQ, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _gravar(d):
    os.makedirs(os.path.dirname(ARQ), exist_ok=True)
    fd = os.open(ARQ, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f)


def codigo(secret_b32, t=None, passo=0):
    chave = base64.b32decode(secret_b32.upper() + "=" * (-len(secret_b32) % 8))
    n = int((t if t is not None else time.time()) // 30) + passo
    h = hmac.new(chave, struct.pack(">Q", n), hashlib.sha1).digest()
    o = h[-1] & 15
    return f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7fffffff) % 1000000:06d}", n


def configurado():
    return bool(_ler().get("ativo"))


def iniciar():
    """Gera um segredo novo (ainda não ativo) e devolve a chave para digitar no app e o endereço otpauth://."""
    s = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
    _gravar({"pendente": s, "ativo": False})
    uri = f"otpauth://totp/FTD%20automa%C3%A7%C3%B5es?secret={s}&issuer=FTD%20automa%C3%A7%C3%B5es"
    return {"segredo": s, "uri": uri, "qr": _qr_svg(uri)}


def _qr_svg(uri):
    """QR code (SVG) do endereço otpauth://, gerado aqui mesmo (biblioteca em scripts/vendor); nada sai do computador."""
    import io
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
    import segno
    b = io.BytesIO()
    segno.make(uri, error="m").save(b, kind="svg", scale=5, border=2, xmldecl=False, svgns=True, nl=False)
    return b.getvalue().decode()


def _bloqueado():
    agora = time.time()
    _erros[:] = [e for e in _erros if agora - e < TRAVA]
    return len(_erros) >= MAX_ERROS


def _confere(segredo, cod, d):
    cod = "".join(ch for ch in str(cod) if ch.isdigit())
    if len(cod) != 6:
        return False
    for passo in (-1, 0, 1):
        c, n = codigo(segredo, passo=passo)
        if hmac.compare_digest(c, cod) and n > d.get("ultimo", 0):
            d["ultimo"] = n
            return True
    return False


def confirmar(cod):
    """Ativa o segundo fator se o código do app bater. Devolve os códigos de recuperação (mostrados uma única vez)."""
    d = _ler()
    if not d.get("pendente"):
        raise RuntimeError("gere a chave primeiro")
    if _bloqueado() or not _confere(d["pendente"], cod, d):
        _erros.append(time.time())
        raise RuntimeError("código errado (ou tentativas demais; espere alguns minutos)")
    rec = [secrets.token_hex(4) for _ in range(8)]
    _gravar({"segredo": d["pendente"], "ativo": True, "ultimo": d["ultimo"], "recuperacao": [hashlib.sha256(r.encode()).hexdigest() for r in rec], "ate": 0})
    return rec


def liberar(cod):
    """Confere o código (ou um de recuperação) e libera as ações por JANELA segundos. Levanta RuntimeError se não valer."""
    d = _ler()
    if not d.get("ativo"):
        raise RuntimeError("o segundo fator não está configurado no computador")
    if _bloqueado():
        raise RuntimeError("tentativas demais; espere alguns minutos")
    h = hashlib.sha256(str(cod).strip().lower().encode()).hexdigest()
    if h in d.get("recuperacao", []):
        d["recuperacao"].remove(h)
    elif not _confere(d["segredo"], cod, d):
        _erros.append(time.time())
        raise RuntimeError("código errado")
    d["ate"] = time.time() + JANELA
    _gravar(d)


def liberado():
    d = _ler()
    return bool(d.get("ativo")) and time.time() < d.get("ate", 0)


def travar():
    d = _ler()
    if d.get("ativo"):
        d["ate"] = 0
        _gravar(d)
