#!/usr/bin/env python3
"""Uma interface única para PRs do Azure DevOps e do Bitbucket.

O id de um PR do Bitbucket é "bb-<número>" (para não colidir com os números do Azure). Cada origem tem o seu
clone espelho: ~/reviews/vulcano.git (Azure) e ~/reviews/vulcano-bb.git (Bitbucket).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import azdo  # noqa: E402
import bitbucket  # noqa: E402
import flags  # noqa: E402


def is_bb(pid):
    return str(pid).startswith("bb-")


def num(pid):
    return str(pid).removeprefix("bb-")


def label(pid):
    return f"Bitbucket #{num(pid)}" if is_bb(pid) else f"PR {pid}"


def mirror(pid):
    return os.path.expanduser("~/reviews/vulcano-bb.git" if is_bb(pid) else os.environ.get("REVIEW_MIRROR", "~/reviews/vulcano.git"))


def env_for(pid, base=None):
    """Ambiente dos scripts de review: aponta para o espelho certo."""
    e = dict(base if base is not None else os.environ)
    e["REVIEW_MIRROR"] = mirror(pid)
    return e


def link(pid):
    return bitbucket.pr_link(num(pid)) if is_bb(pid) else azdo.pr_link(pid)


def detail(pid):
    return bitbucket.pr_detail(num(pid)) if is_bb(pid) else azdo.pr_detail(pid)


def my_vote(pid):
    return bitbucket.my_vote(num(pid)) if is_bb(pid) else azdo.my_vote(pid)


def approve(pid):
    return bitbucket.approve(num(pid)) if is_bb(pid) else azdo.approve(pid)


def request_changes(pid):
    return bitbucket.request_changes(num(pid)) if is_bb(pid) else azdo.request_changes(pid)


def comment(pid, text):
    return bitbucket.comment(num(pid), text) if is_bb(pid) else azdo.comment(pid, text)


def auto_approve(pid):
    """Aprovar sozinho? Azure: AUTO_APPROVE (padrão 1). Bitbucket: BB_AUTO_APPROVE (padrão 0: só avisa)."""
    chave = flags.get("aprovar_sozinho")  # chave da tela /prs, quando foi mexida, vale para os dois
    if chave is not None:
        return chave
    if is_bb(pid):
        return (azdo.ENV.get("BB_AUTO_APPROVE") or os.environ.get("BB_AUTO_APPROVE") or "0") == "1"
    return (azdo.ENV.get("AUTO_APPROVE") or os.environ.get("AUTO_APPROVE") or "1") == "1"


def pending():
    """PRs pendentes de todas as origens configuradas; cada item ganha 'source' ('azure' ou 'bitbucket')."""
    out = []
    if azdo.configured():
        out += [{**p, "source": "azure"} for p in azdo.pending_prs()]
    if bitbucket.configured():
        try:
            out += [{**p, "id": f"bb-{p['id']}", "source": "bitbucket"} for p in bitbucket.pending_prs()]
        except Exception as e:  # noqa: BLE001 - uma origem fora do ar não derruba a outra
            print("bitbucket:", e, file=sys.stderr)
    return out


def mine():
    """PRs abertos que EU criei, de todas as origens (fora rascunho). Cada item ganha 'source'."""
    out = []
    if azdo.configured():
        data = azdo.get(f"{azdo.repo_url()}/pullrequests", {"searchCriteria.status": "active", "searchCriteria.creatorId": azdo.me(), "api-version": "7.1"})
        out += [{"id": p["pullRequestId"], "title": p["title"], "branch": p["sourceRefName"].removeprefix("refs/heads/"),
                 "target": p["targetRefName"].removeprefix("refs/heads/"), "source": "azure"} for p in data["value"] if not p.get("isDraft")]
    if bitbucket.configured():
        try:
            out += [{**p, "id": f"bb-{p['id']}", "source": "bitbucket"} for p in bitbucket.my_open_prs()]
        except Exception as e:  # noqa: BLE001 - uma origem fora do ar não derruba a outra
            print("bitbucket:", e, file=sys.stderr)
    return out


def is_mine(pid):
    """O PR é meu? Se não der para saber (API fora), levanta erro: quem vota trata isso como "não votar"."""
    return any(str(p["id"]) == str(pid) for p in mine())


def fetch(pid, d, git):
    """Baixa para o espelho os commits do PR. Azure aceita buscar por hash; o Bitbucket é mais seguro por nome de branch."""
    if is_bb(pid):
        git("fetch", "-q", "origin", f"+refs/heads/{d['branch']}:refs/remotes/origin/{d['branch']}",
            f"+refs/heads/{d['target']}:refs/remotes/origin/{d['target']}")
    else:
        git("fetch", "-q", "origin", d["source"], d["targetCommit"])
