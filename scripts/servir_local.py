#!/usr/bin/env python3
"""Sert la page en local avec la même arborescence que GitHub Pages :
   /            -> site/   (index.html, style.css, app.js)
   /data/*.json -> data/   (nantes_seances.json, exemple_seances.json)

Les fichiers sont lus à chaque requête : une modification est visible au rechargement.

Usage : python scripts/servir_local.py [--port 8000]
Puis ouvrir http://127.0.0.1:8000/                     (données réelles)
         ou http://127.0.0.1:8000/?donnees=exemple      (données d'exemple)
"""
from __future__ import annotations

import argparse
import http.server
import posixpath
import urllib.parse
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SITE = RACINE / "site"
DATA = RACINE / "data"


class Gestionnaire(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        chemin = posixpath.normpath(urllib.parse.unquote(urllib.parse.urlsplit(path).path))
        morceaux = [m for m in chemin.split("/") if m and m not in (".", "..")]
        if morceaux[:1] == ["data"] and len(morceaux) == 2 and morceaux[1].endswith(".json"):
            return str(DATA / morceaux[1])
        return str(SITE.joinpath(*morceaux)) if morceaux else str(SITE)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def main() -> None:
    p = argparse.ArgumentParser(description="Serveur local de test")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), Gestionnaire) as serveur:
        print(f"Site servi sur http://127.0.0.1:{args.port}/  (Ctrl+C pour arrêter)")
        serveur.serve_forever()


if __name__ == "__main__":
    main()
