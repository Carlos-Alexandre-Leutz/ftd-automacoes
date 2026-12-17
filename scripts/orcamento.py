"""Orçamento do plano do Claude (limite de 5 horas) para as automações: PRs, bugs e QA.

Mede a % REAL do limite de 5 h (a mesma que o /usage do Claude Code mostra), lida com o login do Claude Code da própria pessoa
(~/.claude/.credentials.json, só em memória; nada é gravado nem enviado a outro lugar além da API da Anthropic).
Regras (configuráveis na barra do painel):
  cota     % do limite de 5 h que o FTD automações pode gastar por janela (o resto é seu: Horômetro, chat, uso manual). Padrão 40.
           O que o FTD gasta é contado à parte (auto_gasto) do que você gasta por fora (fora_gasto).
  passo    avisa a cada N% que as automações gastaram. Padrão 10.
  pausado  True = nenhuma automação começa nem continua.
Quem usa: tick.py (PRs), bugs.py (correção e teste na tela), qa/engine.py (QA). O que não passa pelo guarda: chat e Horômetro.
"""
import calendar
import contextlib
import fcntl
import json
import os
import threading
import time
import urllib.request
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "..", "runs")
CONFIG = os.path.expanduser("~/.config/ftd-automacoes/orcamento.json")
ESTADO = os.path.join(RUNS, "orcamento.json")
ATIVOS = os.path.join(RUNS, "orcamento-ativos")
CRED = os.path.expanduser("~/.claude/.credentials.json")
PADRAO = {"cota": 40, "passo": 10, "pausado": False}
CACHE = 45  # segundos: várias chamadas seguidas usam a mesma leitura
_lock = threading.RLock()


def config():
    try:
        d = json.load(open(CONFIG, encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    out = dict(PADRAO)
    for k in ("cota", "passo"):
        if isinstance(d.get(k), (int, float)) and not isinstance(d.get(k), bool) and 0 <= d[k] <= 100:
            out[k] = d[k]
    if isinstance(d.get("pausado"), bool):
        out["pausado"] = d["pausado"]
    out["passo"] = out["passo"] or PADRAO["passo"]
    return out


def salvar(valores):
    d = config()
    for k, v in (valores or {}).items():
        if k in ("cota", "passo") and isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 100:
            d[k] = v
        elif k == "pausado" and isinstance(v, bool):
            d[k] = v
    d["passo"] = d["passo"] or PADRAO["passo"]
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONFIG)
    return d


def _ler_uso():
    """(pct, resets_em_epoch, pct_semana) do limite de 5 h, ou levanta RuntimeError com o motivo."""
    try:
        cred = json.load(open(CRED, encoding="utf-8"))["claudeAiOauth"]
    except (OSError, ValueError, KeyError):
        raise RuntimeError("login do Claude Code não encontrado (rode `claude` e faça /login)")
    if cred.get("expiresAt") and cred["expiresAt"] / 1000 < time.time():
        raise RuntimeError("login do Claude Code expirou (abra o `claude` uma vez para renovar)")
    req = urllib.request.Request("https://api.anthropic.com/api/oauth/usage", headers={
        "Authorization": "Bearer " + cred["accessToken"], "anthropic-beta": "oauth-2025-04-20", "User-Agent": "ftd-automacoes"})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=15))
        h = d["five_hour"]
        fim = calendar.timegm(time.strptime(h["resets_at"][:19], "%Y-%m-%dT%H:%M:%S"))  # resets_at vem em UTC
        sem = (d.get("seven_day") or {}).get("utilization_precise")
        return float(h.get("utilization_precise", h["utilization"])), fim, sem
    except Exception as e:  # noqa: BLE001
        raise RuntimeError("não consegui ler o uso do plano: %s" % str(e)[:80])


def _estado():
    try:
        return json.load(open(ESTADO, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _gravar(st):
    os.makedirs(RUNS, exist_ok=True)
    tmp = ESTADO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f)
    os.replace(tmp, ESTADO)


@contextlib.contextmanager
def _trava():
    os.makedirs(RUNS, exist_ok=True)
    with _lock, open(os.path.join(RUNS, "orcamento.lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _vivo(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def n_ativos():
    n = 0
    try:
        nomes = os.listdir(ATIVOS)
    except OSError:
        return 0
    for nome in nomes:
        try:
            if _vivo(int(nome.split("-")[0])):
                n += 1
            else:
                os.remove(os.path.join(ATIVOS, nome))
        except (ValueError, OSError):
            pass
    return n


def _avisar(titulo, corpo, kind):
    try:
        import notify
        notify.send(titulo, corpo, kind)
    except Exception:  # noqa: BLE001 - aviso é um extra
        pass


def amostrar(forcar=False):
    """Lê a % do plano (no máximo 1 vez a cada 45 s), atribui às automações o que subiu enquanto havia alguma rodando e avisa a cada passo.
    Devolve o estado. Se não deu para ler, devolve o último estado com 'erro'."""
    with _trava():
        st = _estado()
        if not forcar and st.get("ts") and time.time() - st["ts"] < (20 if st.get("erro") else CACHE):
            return st
        cfg = config()
        try:
            pct, fim, sem = _ler_uso()
        except RuntimeError as e:
            st.update(erro=str(e), ts=time.time())
            _gravar(st)
            return st
        janela = int(fim // 60)
        if st.get("janela") != janela:  # janela nova de 5 h: zera; o que já estava usado antes de medir conta como seu (fora)
            st.update(janela=janela, auto_gasto=0.0, fora_gasto=round(pct, 2), avisados=[], ultimo_pct=pct, bloqueio_avisado="")
        else:
            delta = max(0.0, pct - st.get("ultimo_pct", pct))
            if "fora_gasto" not in st:
                st["fora_gasto"] = round(max(0.0, pct - st.get("auto_gasto", 0.0)), 2)
            elif n_ativos() > 0:  # subiu enquanto uma automação rodava: é do FTD automações
                st["auto_gasto"] = round(st.get("auto_gasto", 0.0) + delta, 2)
            else:  # subiu sem nenhuma automação: é seu (chat, desktop, Horômetro)
                st["fora_gasto"] = round(st["fora_gasto"] + delta, 2)
        st.update(pct=pct, fim=fim, semana=sem, ultimo_pct=pct, ts=time.time(), erro=None)
        passo = cfg["passo"]
        for k in range(1, int(st["auto_gasto"] // passo) + 1):
            marca = int(k * passo)
            if marca not in st.setdefault("avisados", []):
                st["avisados"].append(marca)
                _avisar("FTD automações: %d%% do limite de 5 h" % st["auto_gasto"], "O FTD automações (PRs, bugs, QA) já gastou %d%% desta janela de 5 h (cota %d%%); o plano todo está em %d%%." % (
                    st["auto_gasto"], cfg["cota"], pct), "aprovado")
        _gravar(st)
        return st


def motivo_bloqueio(st=None):
    """None se as automações podem rodar; senão o texto do motivo (com a hora em que volta, quando é por limite)."""
    st = st or amostrar()
    cfg = config()
    if cfg["pausado"]:
        return "Automações pausadas por você (chave na barra do painel)."
    if st.get("erro") or st.get("pct") is None:
        return None  # sem leitura: não trava tudo (o painel mostra o aviso); o limite por tokens de cada execução continua valendo
    volta = time.strftime("%H:%M", time.localtime(st["fim"]))
    if st.get("auto_gasto", 0) >= cfg["cota"]:
        return "O FTD automações já gastou %d%% do limite desta janela de 5 h (a cota dele é %d%%; o resto é seu). Volta às %s, ou aumente a cota na barra." % (st["auto_gasto"], cfg["cota"], volta)
    if st["pct"] >= 100:
        return "O limite de 5 h do plano acabou. Volta às %s." % volta
    return None


def bloqueado(avisar=True):
    """Texto do bloqueio, ou None. Avisa (som e notificação) uma vez por janela e por motivo."""
    st = amostrar()
    m = motivo_bloqueio(st)
    if m and avisar:
        with _trava():
            s2 = _estado()
            if s2.get("bloqueio_avisado") != m[:40]:
                s2["bloqueio_avisado"] = m[:40]
                _gravar(s2)
                _avisar("Automações bloqueadas", m, "manual")
    return m


@contextlib.contextmanager
def rodando(nome="automacao"):
    """Marca que uma automação está gastando o plano (a % que subir enquanto isso conta como delas). Use em volta de cada chamada do Claude."""
    amostrar()  # o que subiu até agora não é desta automação
    os.makedirs(ATIVOS, exist_ok=True)
    marca = os.path.join(ATIVOS, "%d-%s" % (os.getpid(), uuid.uuid4().hex[:8]))
    open(marca, "w").write(nome)
    try:
        yield
    finally:
        try:
            amostrar(forcar=True)
        finally:
            try:
                os.remove(marca)
            except OSError:
                pass


def vista():
    """Para a barra do painel. auto = o que o FTD automações gastou; fora = o que você gastou fora dele; livre_ftd = o que ainda pode gastar; reservado = não pode tocar."""
    st = amostrar()
    cfg = config()
    fim, pct = st.get("fim"), st.get("pct")
    auto = st.get("auto_gasto", 0)
    fora = st.get("fora_gasto", 0 if pct is None else max(0.0, pct - auto))
    livre_ftd = None if pct is None else max(0.0, min(cfg["cota"] - auto, 100 - pct))
    return {"pct": pct, "livre": None if pct is None else round(100 - pct, 1), "inicio": fim and fim - 5 * 3600, "fim": fim, "semana": st.get("semana"),
            "auto_gasto": auto, "fora_gasto": fora, "livre_ftd": livre_ftd, "reservado": max(0.0, 100 - cfg["cota"]), "ativos": n_ativos(),
            "erro": st.get("erro"), "bloqueio": motivo_bloqueio(st), "config": cfg}
