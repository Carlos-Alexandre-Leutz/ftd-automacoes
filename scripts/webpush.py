#!/usr/bin/env python3
"""Push para o celular (Web Push, RFC 8030/8291/8292), sem serviço de terceiros além do push do próprio navegador (Apple/Google).

O site (web/shim.js) guarda a inscrição de cada aparelho em `ctl/<uid>/fila/<hash>` (campo `pushes`); o painel copia para
runs/push-subs.json (dashboard.nuvem_loop). `enviar()` cifra a mensagem para cada aparelho e entrega. Chaves VAPID em runs/vapid.json.
"""
import base64
import json
import os
import struct
import time
import urllib.error
import urllib.parse
import urllib.request

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "..", "runs")
SUBS = os.path.join(RUNS, "push-subs.json")
VAPID = os.path.join(RUNS, "vapid.json")
SITE = "https://carlos-alexandre-leutz.github.io/ftd-automacoes/"  # identifica o remetente ao serviço de push (VAPID sub)


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _chave():
    try:
        d = json.load(open(VAPID, encoding="utf-8"))
        return serialization.load_der_private_key(_unb64(d["privada"]), None)
    except (OSError, ValueError, KeyError):
        k = ec.generate_private_key(ec.SECP256R1())
        os.makedirs(RUNS, exist_ok=True)
        fd = os.open(VAPID, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"privada": _b64(k.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))}, f)
        return k


def _pub(k):
    return k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def chave_publica():
    """applicationServerKey que o site usa para se inscrever."""
    return _b64(_pub(_chave()))


def _jwt(endpoint, k):
    u = urllib.parse.urlsplit(endpoint)
    seg = lambda o: _b64(json.dumps(o, separators=(",", ":")).encode())  # noqa: E731
    msg = seg({"typ": "JWT", "alg": "ES256"}) + "." + seg({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": SITE})
    r, s = decode_dss_signature(k.sign(msg.encode(), ec.ECDSA(hashes.SHA256())))
    return msg + "." + _b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))


def cifrar(sub, payload):
    """aes128gcm (RFC 8291) para a inscrição `sub` ({endpoint, keys:{p256dh, auth}})."""
    ua = _unb64(sub["keys"]["p256dh"])
    auth = _unb64(sub["keys"]["auth"])
    eph = ec.generate_private_key(ec.SECP256R1())
    eph_pub = _pub(eph)
    segredo = eph.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua))
    prk = HKDF(hashes.SHA256(), 32, auth, b"WebPush: info\0" + ua + eph_pub).derive(segredo)
    sal = os.urandom(16)
    cek = HKDF(hashes.SHA256(), 16, sal, b"Content-Encoding: aes128gcm\0").derive(prk)
    nonce = HKDF(hashes.SHA256(), 12, sal, b"Content-Encoding: nonce\0").derive(prk)
    return sal + struct.pack(">IB", 4096, len(eph_pub)) + eph_pub + AESGCM(cek).encrypt(nonce, payload + b"\x02", None)


def inscricoes():
    try:
        return json.load(open(SUBS, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guardar(subs):
    os.makedirs(RUNS, exist_ok=True)
    json.dump(subs, open(SUBS, "w", encoding="utf-8"))


def enviar(titulo, corpo="", url="./", tag=None):
    """Entrega o aviso a todos os aparelhos inscritos. Nunca levanta erro (aviso é um extra). Devolve quantos receberam."""
    ok = 0
    try:
        subs = inscricoes()
        if not subs:
            return 0
        k = _chave()
        dados = json.dumps({"title": titulo[:120], "body": corpo[:300], "url": url, "tag": tag}, ensure_ascii=False).encode()
        for sid, sub in list(subs.items()):
            try:
                req = urllib.request.Request(sub["endpoint"], data=cifrar(sub, dados), method="POST", headers={
                    "Authorization": f"vapid t={_jwt(sub['endpoint'], k)}, k={_b64(_pub(k))}", "Content-Encoding": "aes128gcm",
                    "Content-Type": "application/octet-stream", "TTL": "3600", "Urgency": "high"})
                urllib.request.urlopen(req, timeout=8).read()
                ok += 1
            except urllib.error.HTTPError as e:
                if e.code in (404, 410):  # aparelho desinstalou ou revogou: esquece
                    subs.pop(sid, None)
                    guardar(subs)
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass
    return ok


if __name__ == "__main__":
    import sys
    print(enviar(sys.argv[1] if len(sys.argv) > 1 else "Teste", sys.argv[2] if len(sys.argv) > 2 else "Aviso de teste do FTD automações"), "aparelho(s)")
