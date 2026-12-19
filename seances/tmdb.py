"""Correspondance AlloCiné -> TMDB, avec cache et corrections manuelles.

API TMDB v3 (documentation vérifiée) :
  - GET /search/movie   : query, year, primary_release_year, language, include_adult…
  - GET /movie/{id}     : supporte append_to_response (ici « release_dates »)
  - release_dates.results[].iso_3166_1 / release_dates[].type (2 = salles limité, 3 = salles)
Authentification : paramètre api_key OU jeton « Bearer » (jeton de lecture, commence par « eyJ »).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path

from .http import ClientHttp, ErreurHttp
from .regles import normaliser_titre

log = logging.getLogger(__name__)

API = "https://api.themoviedb.org/3"
BASE_IMAGES = "https://image.tmdb.org/t/p/"
MAX_CANDIDATS = 10
TOLERANCE_DUREE = 5  # minutes


# --------------------------------------------------------------------------- score (fonctions pures)

def similarite_titres(film: dict, candidat: dict) -> float:
    """Meilleure similarité entre les titres AlloCiné (FR, original) et TMDB (FR, original)."""
    cotes_a = {normaliser_titre(film.get("titre")), normaliser_titre(film.get("titre_original"))} - {""}
    cotes_b = {normaliser_titre(candidat.get("title")), normaliser_titre(candidat.get("original_title"))} - {""}
    if not cotes_a or not cotes_b:
        return 0.0
    return max(SequenceMatcher(None, a, b).ratio() for a in cotes_a for b in cotes_b)


def score_annee(annee_film: int | None, candidat: dict) -> float:
    brut = (candidat.get("release_date") or "")[:4]
    if not annee_film or not brut.isdigit():
        return 0.5  # inconnu : neutre
    ecart = abs(int(brut) - int(annee_film))
    return {0: 1.0, 1: 0.6}.get(ecart, 0.0)


def score_candidat(film: dict, candidat: dict) -> float:
    return round(0.7 * similarite_titres(film, candidat) + 0.3 * score_annee(film.get("annee"), candidat), 3)


def choisir(film: dict, candidats: list[dict], seuil: float, ecart: float) -> tuple[str, dict | None, list]:
    """Renvoie ("ok", candidat, classement) | ("ambigu", None, classement) | ("aucun", None, classement)."""
    classes = sorted(((score_candidat(film, c), c) for c in candidats[:MAX_CANDIDATS]),
                     key=lambda x: x[0], reverse=True)
    if not classes or classes[0][0] < seuil:
        return "aucun", None, classes
    if len(classes) > 1 and classes[0][0] - classes[1][0] < ecart:
        return "ambigu", None, classes
    return "ok", classes[0][1], classes


# --------------------------------------------------------------------------- client + cache

class Tmdb:
    def __init__(self, cfg_tmdb: dict, chemin_cache: Path, chemin_overrides: Path,
                 http: ClientHttp | None = None, cle_api: str | None = None,
                 maintenant: datetime | None = None):
        self.cfg = cfg_tmdb
        self.http = http if cle_api else None  # sans clé : cache seul
        self.cle_api = cle_api
        self.maintenant = maintenant or datetime.now()
        self.chemin_cache = chemin_cache
        self.cache = _lire_json(chemin_cache, {"films": {}, "correspondances": {}})
        self.cache.setdefault("films", {})
        self.cache.setdefault("correspondances", {})
        overrides = _lire_json(chemin_overrides, {})
        self.overrides = {k: int(v) for k, v in overrides.items() if not k.startswith("_") and v}
        self.nb_appels = 0

    @property
    def en_ligne(self) -> bool:
        return self.http is not None

    # -- appels API
    def _get(self, chemin: str, params: dict) -> dict:
        params = {**params}
        entetes = {}
        if self.cle_api.startswith("eyJ"):
            entetes["Authorization"] = f"Bearer {self.cle_api}"
        else:
            params["api_key"] = self.cle_api
        self.nb_appels += 1
        return self.http.get_json(f"{API}{chemin}", params=params, headers=entetes)

    def _rechercher(self, requete: str, annee: int | None) -> list[dict]:
        params = {"query": requete, "language": "fr-FR", "include_adult": "false"}
        if annee:
            params["primary_release_year"] = str(annee)
        return self._get("/search/movie", params).get("results") or []

    # -- correspondance
    def identifier(self, film: dict) -> tuple[int | None, dict | None]:
        """Renvoie (tmdb_id, None) ou (None, informations pour « non_identifies »)."""
        titre = film.get("titre") or ""
        ac = str(film.get("allocine_id"))

        # 1. Correction manuelle : titre AlloCiné exact, ou « ac{id AlloCiné} »
        for cle in (titre, f"ac{ac}"):
            if cle in self.overrides:
                return self.overrides[cle], None

        # 2. Cache : jamais réinterrogé, sauf échec ancien
        corr = self.cache["correspondances"].get(ac)
        if corr:
            if corr.get("tmdb_id"):
                return int(corr["tmdb_id"]), None
            le = _date(corr.get("le"))
            delai = timedelta(days=int(self.cfg.get("reessai_non_identifies_jours", 7)))
            if not self.en_ligne or (le and self.maintenant - le < delai):
                return None, _non_identifie(film, corr.get("raison"), corr.get("candidats"))

        if not self.en_ligne:
            return None, _non_identifie(film, "TMDB non interrogé (pas de clé ou mode hors ligne)", [])

        # 3. Recherche : titre original + année -> titre FR + année -> titre seul
        seuil = float(self.cfg.get("seuil_confiance", 0.8))
        ecart = float(self.cfg.get("ecart_minimal", 0.1))
        essais = []
        if film.get("titre_original") and film.get("annee"):
            essais.append(("original+annee", film["titre_original"], film["annee"]))
        if titre and film.get("annee") and normaliser_titre(titre) != normaliser_titre(film.get("titre_original")):
            essais.append(("fr+annee", titre, film["annee"]))
        if titre:
            essais.append(("titre_seul", titre, None))

        raison, candidats = "aucun résultat TMDB", []
        try:
            for methode, requete, annee in essais:
                resultats = self._rechercher(requete, annee)
                statut, choix, classes = choisir(film, resultats, seuil, ecart)
                if statut != "ok":
                    # Départage factuel : un seul candidat au titre quasi identique ET à la bonne durée
                    choix = self._departager_par_duree(film, classes)
                    if choix:
                        statut, methode = "ok", f"{methode}+duree"
                        classes = [(s, c) for s, c in classes if c is choix] + classes
                if statut == "ok":
                    tid = int(choix["id"])
                    self.cache["correspondances"][ac] = {
                        "tmdb_id": tid, "titre": titre, "score": classes[0][0],
                        "methode": methode, "le": self.maintenant.isoformat(timespec="seconds"),
                    }
                    log.info("TMDB : « %s » -> %s (%s, score %.2f)", titre, tid, methode, classes[0][0])
                    return tid, None
                if classes:
                    candidats = [int(c["id"]) for _, c in classes[:3]]
                    scores = "/".join(f"{s:.2f}" for s, _ in classes[:2])
                    raison = (f"ambigu ({methode}) : scores {scores}" if statut == "ambigu"
                              else f"score insuffisant ({methode}) : meilleur {classes[0][0]:.2f}")
                if statut == "ambigu":
                    break  # ne pas deviner
        except ErreurHttp as exc:
            log.warning("TMDB indisponible pour « %s » : %s", titre, exc)
            return None, _non_identifie(film, "erreur réseau TMDB", [])

        self.cache["correspondances"][ac] = {
            "tmdb_id": None, "titre": titre, "raison": raison, "candidats": candidats,
            "le": self.maintenant.isoformat(timespec="seconds"),
        }
        log.info("TMDB : « %s » non identifié — %s", titre, raison)
        return None, _non_identifie(film, raison, candidats)

    def _departager_par_duree(self, film: dict, classes: list) -> dict | None:
        """Parmi les 3 meilleurs candidats au titre quasi identique (≥ 0,95), retient l'UNIQUE
        dont la durée TMDB est à ± TOLERANCE_DUREE min de la durée AlloCiné. Sinon None."""
        duree = film.get("duree_min")
        if not duree:
            return None
        proches = [c for _, c in classes[:3] if similarite_titres(film, c) >= 0.95]
        if not proches:
            return None
        retenus = []
        for c in proches:
            d = self._duree(int(c["id"]))
            if d and abs(d - duree) <= TOLERANCE_DUREE:
                retenus.append(c)
        return retenus[0] if len(retenus) == 1 else None

    def _duree(self, tmdb_id: int) -> int | None:
        """Durée TMDB d'un candidat (mise en cache dans « durees »)."""
        durees = self.cache.setdefault("durees", {})
        cle = str(tmdb_id)
        if cle not in durees:
            durees[cle] = self._get(f"/movie/{tmdb_id}", {"language": "fr-FR"}).get("runtime") or None
        return durees[cle]

    # -- métadonnées
    def details(self, tmdb_id: int) -> dict | None:
        cle = str(tmdb_id)
        if cle in self.cache["films"]:
            return self.cache["films"][cle]
        if not self.en_ligne:
            return None
        try:
            d = self._get(f"/movie/{tmdb_id}", {"language": "fr-FR", "append_to_response": "release_dates"})
        except ErreurHttp as exc:
            log.warning("TMDB : détails %s indisponibles : %s", tmdb_id, exc)
            return None
        dates_fr = []
        for pays in ((d.get("release_dates") or {}).get("results") or []):
            if pays.get("iso_3166_1") == "FR":
                dates_fr += [r["release_date"][:10] for r in pays.get("release_dates") or []
                             if r.get("type") in (2, 3) and r.get("release_date")]
        poster = d.get("poster_path")
        fiche = {
            "id": int(d["id"]),
            "titre": d.get("title"),
            "titre_original": d.get("original_title"),
            "affiche": f"{BASE_IMAGES}{self.cfg.get('taille_affiche', 'w342')}{poster}" if poster else None,
            "synopsis": (d.get("overview") or "").strip() or None,
            "duree_min": d.get("runtime") or None,
            "date_sortie_fr": min(dates_fr) if dates_fr else None,
        }
        self.cache["films"][cle] = fiche
        return fiche

    def enregistrer_cache(self) -> None:
        self.chemin_cache.parent.mkdir(parents=True, exist_ok=True)
        self.chemin_cache.write_text(
            json.dumps(self.cache, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def _non_identifie(film: dict, raison: str | None, candidats: list | None) -> dict:
    return {
        "allocine_id": film.get("allocine_id"),
        "titre": film.get("titre"),
        "titre_original": film.get("titre_original"),
        "annee": film.get("annee"),
        "raison": raison or "inconnue",
        "candidats": candidats or [],
    }


def _lire_json(chemin: Path, defaut):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return defaut
    except json.JSONDecodeError as exc:
        log.error("Fichier JSON illisible %s : %s — ignoré", chemin, exc)
        return defaut


def _date(texte: str | None) -> datetime | None:
    try:
        d = datetime.fromisoformat(texte) if texte else None
    except ValueError:
        return None
    return d
