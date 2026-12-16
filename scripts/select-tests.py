#!/usr/bin/env python3
"""Escolhe os testes do bloco alterado por um PR.

Uso: select-tests.py <pr-id>   (imprime JSON: {"mode": "related"|"full"|"none", "classes": [...], "files": [...]})

Para cada arquivo PHP alterado em app/, procura (git grep -w) nos testes quem referencia a classe.
Arquivos de teste alterados entram direto. Se muitos testes casarem (código compartilhado), roda a suíte inteira;
se nenhum casar, mode=none (o veredito não aprova sem teste cobrindo).
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import azdo  # noqa: E402
import prsource  # noqa: E402

MIRROR = os.path.expanduser(os.environ.get("REVIEW_MIRROR", "~/reviews/vulcano.git"))
MAX_CLASSES = int(os.environ.get("MAX_RELATED_TESTS", "60"))


def git(*a):
    r = subprocess.run(["git", "-C", MIRROR, *a], capture_output=True, text=True)
    return r.stdout


def select(changed, src, git=git):
    """Testes do bloco alterado: `changed` são os arquivos do diff e `src` o commit com o código novo."""
    classes, files = set(), set()
    for f in changed:
        if f.startswith("tests/") and f.endswith("Test.php"):
            classes.add(os.path.basename(f)[:-4]); files.add(f)
        elif f.startswith("app/") and f.endswith(".php"):
            name = os.path.basename(f)[:-4]
            for hit in git("grep", "-l", "-w", name, src, "--", "tests").splitlines():
                p = hit.split(":", 1)[1]
                if p.endswith("Test.php"):
                    classes.add(os.path.basename(p)[:-4]); files.add(p)
    if not classes:
        return {"mode": "none", "classes": [], "files": [], "changed": changed}
    mode = "full" if len(classes) > MAX_CLASSES else "related"
    return {"mode": mode, "classes": sorted(classes), "files": sorted(files), "changed": changed}


def main():
    d = prsource.detail(sys.argv[1])
    src, tgt = d["source"], d["targetCommit"]
    prsource.fetch(sys.argv[1], d, git)
    base = git("merge-base", tgt, src).strip()
    changed = [l.split("\t")[-1] for l in git("diff", "--name-status", base, src).splitlines()]
    print(json.dumps(select(changed, src), ensure_ascii=False))


if __name__ == "__main__":
    main()
