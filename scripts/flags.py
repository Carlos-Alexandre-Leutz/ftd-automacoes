"""Chaves da tela /prs, com efeito imediato (sem reiniciar), salvas para sempre em ~/.config/ftd-automacoes/flags.json
(fora de runs/, que é descartável, e fora do git). Só mudam quando você mexe na tela.

aprovar_sozinho  None = segue a configuração (AUTO_APPROVE / BB_AUTO_APPROVE); True/False = vale para todos os PRs.
comentar_sozinho  True = o painel posta sozinho o comentário sugerido (veredito comentar ou alterar) e, no veredito alterar, vota "solicitar alterações".
teste_tela      True (padrão) = o Claude testa o PR na tela (Vulcano local); False = só lê o código, roda os testes e valida as regras de negócio (gasta bem menos do plano).
sem_teste_ok     True = PR que só ficaria em revisão manual por falta de teste que cubra a área alterada pode ser aprovado sozinho.
"""
import json
import os

FILE = os.path.expanduser("~/.config/ftd-automacoes/flags.json")
ANTIGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runs", "flags.json")  # onde ficava antes
PADRAO = {"aprovar_sozinho": None, "sem_teste_ok": False, "comentar_sozinho": False, "teste_tela": True}


def load():
    d = {}
    for f in (FILE, ANTIGO):  # se ainda só existe o arquivo antigo, usa ele (e o próximo salvar já grava no novo)
        try:
            d = json.load(open(f, encoding="utf-8"))
            break
        except (OSError, ValueError):
            continue
    return {k: (d[k] if isinstance(d.get(k), bool) else v) for k, v in PADRAO.items()}


def get(nome):
    return load()[nome]


def save(valores):
    d = load()
    for k, v in valores.items():
        if k in PADRAO and isinstance(v, bool):
            d[k] = v
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    tmp = FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.chmod(tmp, 0o600)
    os.replace(tmp, FILE)  # troca atômica: nunca fica meio escrito
    return d
