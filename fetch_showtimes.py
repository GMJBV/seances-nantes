#!/usr/bin/env python3
"""Collecte des séances (AlloCiné) -> enrichissement TMDB -> data/nantes_seances.json.

Exemples :
  python fetch_showtimes.py                 # collecte réelle (clé TMDB lue dans l'env ou .env)
  python fetch_showtimes.py --dry-run       # sans réseau : fixtures de tests/fixtures/
  python fetch_showtimes.py --cinemas katorza,cinematographe --jours 3
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

from seances.allocine import ErreurAllocine, collecter_salle, lecteur_reseau
from seances.config import RACINE, charger_config
from seances.http import ClientHttp
from seances.sortie import assembler, construire_films, construire_ios, fusionner_donnees_conservees
from seances.tmdb import Tmdb

log = logging.getLogger("fetch_showtimes")
FIXTURES = RACINE / "tests" / "fixtures"


def lire_env_local() -> None:
    """Charge un fichier .env local (KEY=valeur) sans écraser l'environnement existant."""
    chemin = RACINE / ".env"
    if not chemin.exists():
        return
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if ligne and not ligne.startswith("#") and "=" in ligne:
            k, v = ligne.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def lecteur_fixtures(dossier: Path):
    """Lit les réponses AlloCiné enregistrées : theater-{code}/d-{jour}/p-{page} -> {code}_{jour}_p{page}.json."""
    def lire(url: str) -> dict:
        morceaux = url.rstrip("/").split("/")
        code = morceaux[-3].removeprefix("theater-")
        jour = morceaux[-2].removeprefix("d-")
        page = morceaux[-1].removeprefix("p-")
        f = dossier / f"{code}_{jour}_p{page}.json"
        if f.exists():
            return json.loads(f.read_text(encoding="utf-8"))
        return {"error": True, "message": "no.showtime.error", "nextDate": None}
    return lire


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Collecte des séances des cinémas nantais.")
    p.add_argument("--dry-run", action="store_true", help="aucun accès réseau : fixtures + cache d'exemple")
    p.add_argument("--sortie", type=Path, help="fichier JSON de sortie")
    p.add_argument("--cinemas", help="liste de clés de cinémas, séparées par des virgules")
    p.add_argument("--jours", type=int, help="horizon en jours (défaut : config)")
    p.add_argument("--maintenant", help="date/heure de référence ISO (tests)")
    p.add_argument("-v", "--verbeux", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbeux else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    cfg = charger_config()
    lire_env_local()

    if args.maintenant:
        maintenant = datetime.fromisoformat(args.maintenant)
        if maintenant.tzinfo is None:
            maintenant = maintenant.replace(tzinfo=cfg.fuseau)
    elif args.dry_run:
        maintenant = datetime(2026, 12, 19, 0, 0, tzinfo=cfg.fuseau)  # date des fixtures
    else:
        maintenant = datetime.now(cfg.fuseau).replace(microsecond=0)

    nb_jours = args.jours or cfg.horizon_jours
    cinemas = cfg.cinemas
    if args.cinemas:
        voulus = {c.strip() for c in args.cinemas.split(",")}
        cinemas = [c for c in cfg.cinemas if c.cle in voulus]

    if args.dry_run:
        sortie = args.sortie or RACINE / "data" / "exemple_seances.json"
        lire = lecteur_fixtures(FIXTURES / "allocine")
        tmdb = Tmdb(cfg.tmdb, FIXTURES / "tmdb_cache_exemple.json", cfg.fichier_overrides_tmdb,
                    maintenant=maintenant)
        log.info("Mode --dry-run : aucune requête réseau, TMDB lu dans le cache d'exemple")
    else:
        sortie = args.sortie or cfg.fichier_sortie
        http = ClientHttp(cfg.reseau)
        lire = lecteur_reseau(http)
        cle = os.environ.get("TMDB_API_KEY", "").strip() or None
        if not cle:
            log.warning("TMDB_API_KEY absente : enrichissement limité au cache existant")
        tmdb = Tmdb(cfg.tmdb, cfg.fichier_cache_tmdb, cfg.fichier_overrides_tmdb,
                    http=ClientHttp({**cfg.reseau, "pause_min_s": 0.1, "pause_max_s": 0.3}),
                    cle_api=cle, maintenant=maintenant)

    precedent = None
    if sortie.exists():
        try:
            precedent = json.loads(sortie.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            log.error("JSON précédent illisible : aucune donnée de secours")

    # 1. Collecte AlloCiné, salle par salle
    brut, statut = {}, {}
    for c in cinemas:
        log.info("▶ %s (%s)", c.nom, c.code_allocine)
        try:
            brut[c.cle] = collecter_salle(lire, c.code_allocine, maintenant.date(), nb_jours)
            statut[c.cle] = {"statut": "ok", "derniere_reussite": maintenant.isoformat(timespec="seconds"),
                             "nb_seances": 0, "erreur": None}
            log.info("  %d séances brutes", len(brut[c.cle]))
        except ErreurAllocine as exc:
            log.error("  ✖ échec : %s", exc)
            ancien = ((precedent or {}).get("statut_sources") or {}).get(c.cle) or {}
            statut[c.cle] = {"statut": "echec", "derniere_reussite": ancien.get("derniere_reussite"),
                             "nb_seances": 0, "erreur": str(exc)[:300]}

    # 2. Enrichissement TMDB + règles métier
    films, non_identifies = construire_films(cfg, brut, tmdb, maintenant)

    # 3. Salles en échec : on garde leurs dernières données connues
    for cle_cinema, st in statut.items():
        if st["statut"] == "echec":
            n = fusionner_donnees_conservees(films, precedent, cle_cinema, maintenant)
            st["statut"] = "echec_donnees_conservees" if n else "echec_sans_donnees"
            log.warning("  %s : %d séances conservées de la dernière collecte", cle_cinema, n)
    for f in films.values():
        for cle_cinema, liste in f["seances"].items():
            if cle_cinema in statut:
                statut[cle_cinema]["nb_seances"] += len(liste)

    doc = assembler(cfg, films, non_identifies, statut, maintenant, exemple=args.dry_run)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sortie_ios = sortie.with_name(f"{sortie.stem}_ios.json")
    sortie_ios.write_text(json.dumps(construire_ios(doc), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if not args.dry_run:
        tmdb.enregistrer_cache()

    nb_s = sum(len(l) for f in doc["films"] for l in f["seances"].values())
    log.info("✔ %d films, %d séances, %d séances spéciales (iOS), %d non identifiés -> %s",
             len(doc["films"]), nb_s, len(doc["seances_speciales"]), len(doc["non_identifies"]),
             sortie.relative_to(RACINE) if sortie.is_relative_to(RACINE) else sortie)
    if tmdb.nb_appels:
        log.info("  %d appels TMDB", tmdb.nb_appels)
    echecs = [k for k, v in statut.items() if v["statut"].startswith("echec")]
    if echecs:
        log.warning("Salles en échec : %s", ", ".join(echecs))
    # Échec total = code retour 1 (le workflow le signale) ; échec partiel = 0
    return 1 if statut and len(echecs) == len(statut) else 0


if __name__ == "__main__":
    sys.exit(main())
