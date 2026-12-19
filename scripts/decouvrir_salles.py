#!/usr/bin/env python3
"""Découverte et validation des codes AlloCiné des 7 salles suivies.

Pour chaque cinéma :
  1. interroge l'autocomplete AlloCiné (/_/autocomplete/{requête}) ;
  2. retient le candidat de type « theater » dont le code postal correspond ;
  3. valide le code en appelant l'endpoint des séances du jour
     (/_/showtimes/theater-{code}/d-{AAAA-MM-JJ}/) ;
  4. écrit le résultat dans data/salles_decouvertes.json.

Endpoints NON officiels : ils peuvent changer sans préavis.
Dépendances : bibliothèque standard uniquement.
Usage : python scripts/decouvrir_salles.py
"""
from __future__ import annotations

import json
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://www.allocine.fr"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
TIMEOUT_S = 20
MAX_ESSAIS = 4
PARIS = ZoneInfo("Europe/Paris")

# Identifiant interne -> requêtes à essayer + code postal attendu (pour lever les homonymies)
CINEMAS = {
    "pathe_nantes": {"nom": "Pathé Nantes", "requetes": ["pathe nantes"], "cp": "44000"},
    "pathe_atlantis": {"nom": "Pathé Atlantis", "requetes": ["pathe atlantis"], "cp": "44800"},
    "katorza": {"nom": "Katorza", "requetes": ["katorza"], "cp": "44000"},
    "cineville_saint_sebastien": {
        "nom": "Cinéville Saint-Sébastien",
        "requetes": ["cineville saint-sebastien"],
        "cp": "44230",
    },
    "cine_pole_sud": {"nom": "Ciné Pôle Sud", "requetes": ["cine pole sud"], "cp": "44115"},
    # AlloCiné référence ce cinéma sous le nom de la commune (circuit « Cinémas Grand Ecran »)
    "grand_ecran_chapelle": {
        "nom": "Grand Écran (La Chapelle-sur-Erdre)",
        "requetes": ["grand ecran chapelle", "la chapelle-sur-erdre"],
        "cp": "44240",
    },
    "cinematographe": {"nom": "Le Cinématographe", "requetes": ["le cinematographe"], "cp": "44000"},
}


def get_json(url: str) -> dict:
    """GET JSON avec retries et backoff exponentiel (1 s, 2 s, 4 s… + gigue)."""
    derniere_erreur: Exception | None = None
    for essai in range(MAX_ESSAIS):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json", "Accept-Language": "fr-FR,fr;q=0.9"},
            )
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as rep:
                return json.loads(rep.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            derniere_erreur = exc
            attente = 2**essai + random.uniform(0, 0.5)
            print(f"   ⚠ essai {essai + 1}/{MAX_ESSAIS} échoué ({exc}) — nouvel essai dans {attente:.1f} s", file=sys.stderr)
            time.sleep(attente)
    raise RuntimeError(f"Échec définitif pour {url} : {derniere_erreur}")


def pause() -> None:
    """Pause de politesse entre deux requêtes (1 à 2 s)."""
    time.sleep(random.uniform(1.0, 2.0))


def chercher_candidats(requete: str) -> list[dict]:
    data = get_json(f"{BASE}/_/autocomplete/{urllib.parse.quote(requete)}")
    return [r for r in data.get("results", []) if r.get("entity_type") == "theater"]


def valider_code(code: str, jour: str) -> dict:
    """Interroge les séances du jour et compte films/séances (toutes pages)."""
    films, seances, page = 0, 0, 1
    while True:
        data = get_json(f"{BASE}/_/showtimes/theater-{code}/d-{jour}/p-{page}/")
        pause()
        if data.get("error"):
            # « no.showtime.error » = aucune séance ce jour-là : réponse vide, pas une panne
            if data.get("message") in ("no.showtime.error", "next.showtime.on"):
                break
            print(f"   ✖ erreur AlloCiné : {data.get('message')} {data.get('messageParam')}", file=sys.stderr)
            return {"ok": False, "erreur": data.get("message")}
        for res in data.get("results", []):
            films += 1
            seances += sum(len(v) for v in res.get("showtimes", {}).values())
        total_pages = (data.get("pagination") or {}).get("totalPages") or 0
        if page >= total_pages:
            break
        page += 1
    return {"ok": True, "films": films, "seances": seances, "prochaine_date": data.get("nextDate")}


def main() -> int:
    jour = datetime.now(PARIS).strftime("%Y-%m-%d")
    racine = Path(__file__).resolve().parent.parent
    sortie = racine / "data" / "salles_decouvertes.json"
    resultat: dict[str, dict] = {}
    echecs = 0

    print(f"Découverte des salles AlloCiné — séances du {jour}\n")
    for cle, info in CINEMAS.items():
        print(f"▶ {info['nom']} ({cle})")
        retenu = None
        for requete in info["requetes"]:
            candidats = chercher_candidats(requete)
            pause()
            for c in candidats:
                d = c.get("data") or {}
                print(f"   · candidat {c['entity_id']} « {c['label']} » — {d.get('zip')} {d.get('city')}")
            retenu = next((c for c in candidats if (c.get("data") or {}).get("zip") == info["cp"]), None)
            if retenu:
                break
        if not retenu:
            print(f"   ✖ aucun candidat avec le code postal {info['cp']}\n")
            resultat[cle] = {"nom": info["nom"], "code_allocine": None, "statut": "introuvable"}
            echecs += 1
            continue

        code = retenu["entity_id"]
        d = retenu.get("data") or {}
        validation = valider_code(code, jour)
        statut = "ok" if validation.get("ok") else "erreur"
        if statut == "ok" and validation["seances"] == 0:
            statut = "ok_sans_seance_aujourdhui"
        print(
            f"   ✔ retenu {code} « {retenu['label']} » — {validation.get('films')} films, "
            f"{validation.get('seances')} séances aujourd'hui [{statut}]\n"
        )
        if statut == "erreur":
            echecs += 1
        resultat[cle] = {
            "nom": info["nom"],
            "code_allocine": code,
            "libelle_allocine": retenu["label"],
            "adresse": f"{d.get('address')}, {d.get('zip')} {d.get('city')}",
            "statut": statut,
            "validation": validation,
        }

    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(
        json.dumps({"verifie_le": datetime.now(PARIS).isoformat(timespec="seconds"), "salles": resultat},
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print("Récapitulatif :")
    for cle, r in resultat.items():
        print(f"  {cle:<28} {str(r.get('code_allocine')):<7} {r['statut']}")
    print(f"\nRésultat écrit dans {sortie.relative_to(racine)}")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
