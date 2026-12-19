"""Collecte et lecture des séances AlloCiné (endpoint JSON non officiel).

Endpoint vérifié le 19/12/2026 :
  GET https://www.allocine.fr/_/showtimes/theater-{code}/d-{AAAA-MM-JJ}/p-{page}/
Un jour sans séance renvoie error=true avec un message de MESSAGES_JOUR_VIDE (et parfois nextDate).
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Callable

from .http import ClientHttp, ErreurHttp
from .regles import parse_duree

log = logging.getLogger(__name__)

URL_SEANCES = "https://www.allocine.fr/_/showtimes/theater-{code}/d-{jour}/p-{page}/"
# Messages observés pour un jour sans séance (balayage du 19/12/2026) :
#   « no.showtime.error » (sans nextDate) et « next.showtime.on » (avec nextDate)
MESSAGES_JOUR_VIDE = {"no.showtime.error", "next.showtime.on"}
MAX_PAGES = 10  # garde-fou


class ErreurAllocine(Exception):
    pass


# Fonction qui renvoie la réponse JSON d'une URL (réseau réel ou fixtures)
Lecteur = Callable[[str], dict]


def lecteur_reseau(http: ClientHttp) -> Lecteur:
    def lire(url: str) -> dict:
        try:
            return http.get_json(url)
        finally:
            http.pause()
    return lire


def collecter_salle(lire: Lecteur, code: str, debut: date, nb_jours: int) -> list[dict]:
    """Renvoie la liste brute {movie, groupe, seance} d'une salle sur l'horizon.

    Lève ErreurAllocine au moindre échec : l'appelant conserve alors les anciennes données.
    """
    fin = debut + timedelta(days=nb_jours)
    jour = debut
    entrees: list[dict] = []
    while jour < fin:
        page, prochain = 1, None
        while page <= MAX_PAGES:
            url = URL_SEANCES.format(code=code, jour=jour.isoformat(), page=page)
            try:
                data = lire(url)
            except ErreurHttp as exc:
                raise ErreurAllocine(f"{code} {jour} : {exc}") from exc
            if not isinstance(data, dict):
                raise ErreurAllocine(f"{code} {jour} : réponse inattendue")
            if data.get("error"):
                if data.get("message") not in MESSAGES_JOUR_VIDE:
                    raise ErreurAllocine(f"{code} {jour} : erreur AlloCiné « {data.get('message')} »")
                prochain = data.get("nextDate")
                break
            resultats = data.get("results")
            if not isinstance(resultats, list):
                raise ErreurAllocine(f"{code} {jour} : champ « results » absent (format modifié ?)")
            for res in resultats:
                movie, groupes = res.get("movie"), res.get("showtimes")
                if not isinstance(movie, dict) or not isinstance(groupes, dict):
                    raise ErreurAllocine(f"{code} {jour} : film sans « movie »/« showtimes »")
                for groupe, liste in groupes.items():
                    for s in liste or []:
                        entrees.append({"movie": movie, "groupe": groupe, "seance": s})
            total = int((data.get("pagination") or {}).get("totalPages") or 0)
            if page >= total:
                break
            page += 1
        # Jour vide : sauter directement au prochain jour annoncé par AlloCiné
        suivant = jour + timedelta(days=1)
        if prochain:
            try:
                d = date.fromisoformat(str(prochain)[:10])
                if d > suivant:
                    suivant = d
            except ValueError:
                pass
        jour = suivant
    return entrees


def _dates_sortie_salle(releases: list) -> tuple[date | None, list[date]]:
    """(première sortie salle FR, dates de ressortie) depuis movie.releases."""
    premieres, ressorties = [], []
    for r in releases or []:
        types = ((r.get("releaseTags") or {}).get("tagTypes")) or []
        drapeaux = ((r.get("releaseTags") or {}).get("tagFlags")) or []
        brut = ((r.get("releaseDate") or {}).get("date")) or ""
        if "THEATER" not in types or not brut:
            continue
        try:
            d = date.fromisoformat(brut[:10])
        except ValueError:
            continue
        if r.get("name") == "ReRelease" or "RERUN" in drapeaux:
            ressorties.append(d)
        elif r.get("name") == "Released":
            premieres.append(d)
    return (min(premieres) if premieres else None), sorted(ressorties)


def film_depuis_allocine(m: dict) -> dict:
    sortie, ressorties = _dates_sortie_salle(m.get("releases"))
    etiquettes = [t.get("name") for t in (m.get("relatedTags") or []) if t.get("name")]
    return {
        "allocine_id": m.get("internalId"),
        "titre": (m.get("title") or "").strip(),
        "titre_original": (m.get("originalTitle") or "").strip() or None,
        "annee": (m.get("data") or {}).get("productionYear"),
        "duree_min": parse_duree(m.get("runtime")),
        "type": m.get("type"),
        "date_sortie_fr": sortie,
        "dates_ressortie": ressorties,
        "patrimoine": any("Patrimoine" in e for e in etiquettes),
        "synopsis": (m.get("synopsis") or "").strip() or None,
        "affiche": (m.get("poster") or {}).get("url"),
        "langues": m.get("languages") or [],
    }


def seance_depuis_allocine(groupe: str, s: dict) -> dict:
    urls = []
    for t in ((s.get("data") or {}).get("ticketing") or []):
        urls.extend(t.get("urls") or [])
    return {
        "debut_local": s.get("startsAt"),
        "groupe": groupe,
        "diffusion": s.get("diffusionVersion"),
        "is_preview": bool(s.get("isPreview")),
        "tags": s.get("tags") or [],
        "reservation": urls[0] if urls else None,
    }
