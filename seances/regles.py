"""Règles métier : version VO/VF, séances spéciales, heure de fin, tranches, identifiants."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import date, datetime, timedelta

# --------------------------------------------------------------------------- durée

_RE_DUREE = re.compile(r"^\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*min)?\s*$", re.I)


def parse_duree(texte: str | None) -> int | None:
    """« 2h 40min » -> 160 ; « 45min » -> 45 ; « 0h 0min » ou illisible -> None."""
    if not texte:
        return None
    m = _RE_DUREE.match(str(texte))
    if not m or not any(m.groups()):
        return None
    total = int(m.group(1) or 0) * 60 + int(m.group(2) or 0)
    return total or None


def fin_estimee(debut: datetime, duree_min: int | None, marge_min: int) -> datetime | None:
    """Début + durée + marge. None si la durée est inconnue."""
    if not duree_min:
        return None
    return debut + timedelta(minutes=duree_min + marge_min)


# --------------------------------------------------------------------------- version

def determiner_version(groupe: str, diffusion: str | None, tags: list[str],
                       langues: list[str] | None = None) -> tuple[str, str]:
    """Renvoie (version, détail).

    version : "VO" ou "VF".
      - ORIGINAL (VO, VOSTFR)            -> VO
      - LOCAL (film francophone en VF)   -> VO, car c'est sa version originale
      - DUBBED (doublé)                  -> VF
      - film muet (langue SILENT)        -> VO (AlloCiné le classe parfois en « DUBBED »)
    """
    groupe = groupe or ""
    if langues and set(langues) == {"SILENT"}:
        version, detail = "VO", "Muet"
    elif diffusion == "ORIGINAL":
        sous_titre = "_st" in groupe or "Showtime.Accessibility.Subtitled" in tags
        version, detail = "VO", ("VOSTFR" if sous_titre else "VO")
    elif diffusion == "LOCAL":
        version, detail = "VO", "VO française"
    elif diffusion == "DUBBED":
        version, detail = "VF", "VF"
    elif "Localization.Version.Original" in tags:
        version, detail = "VO", "VO"
    else:
        # Valeur inconnue : prudence, on la range en VF
        version, detail = "VF", "VF"
    if groupe.endswith("_sme") or "Showtime.Accessibility.HearingImpaired" in tags:
        detail += " (SME)"
    return version, detail


# --------------------------------------------------------------------------- tranches

def tranche_horaire(debut: datetime, tranches: dict[str, tuple[int, int]], nuit_jusqua: int = 0) -> str:
    """Matin < 12 h, Après-midi 12–18 h, Soirée 18–22 h, Nuit ≥ 22 h (et après minuit)."""
    h = debut.hour
    if h < nuit_jusqua and "nuit" in tranches:
        return "nuit"
    for nom, (a, b) in tranches.items():
        if a <= h < b:
            return nom
    return "nuit"


# --------------------------------------------------------------------------- formats

_FORMATS = {
    "Format.Projection.Imax": "IMAX",
    "Format.Projection.3d": "3D",
    "Format.Projection.4k": "4K",
    "Format.Projection.Laser": "Laser",
    "Auditorium.Experience.4dx": "4DX",
    "Auditorium.Experience.DolbyAtmos": "Dolby Atmos",
    "Auditorium.Experience.InfinityVision": "Infinity Vision",
    "Auditorium.Experience.PLF": "Grand format",
    "Auditorium.Experience.ScreenX": "ScreenX",
    "Auditorium.Experience.DolbyCinema": "Dolby Cinema",
    "Auditorium.Comfort.ElectricReclinerSeats": "Fauteuils inclinables",
}


def formats_lisibles(tags: list[str]) -> list[str]:
    return [_FORMATS[t] for t in tags if t in _FORMATS]


# --------------------------------------------------------------------------- séances spéciales

def _sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn")


# Mots-clés d'avant-première dans le titre
_RE_PREVIEW = re.compile(r"avant[- ]?premi[eè]re", re.I)
# Mentions de reprise / patrimoine dans le titre
_RE_REDIFF = re.compile(r"\b(reprise|r[ée]trospective|version restaur[ée]e|restaur[ée]e? en 4k|copie restaur[ée]e)\b", re.I)
# Mentions d'événement dans le titre (volontairement prudentes : « Rencontres du 3e type » ne doit pas matcher)
_RE_EVENEMENT = re.compile(
    r"(cin[ée][- ]?d[ée]bat|cin[ée][- ]?concert|cin[ée][- ]?rencontre|cin[ée][- ]?conf[ée]rence|"
    r"cin[ée][- ]?club|cin[ée][- ]?go[uû]ter|rencontre avec|en pr[ée]sence d[eu']|suivie? d'un d[ée]bat|"
    r"\+\s*d[ée]bat|\bfestival\b|soir[ée]e sp[ée]ciale|s[ée]ance sp[ée]ciale|marathon|retransmission|"
    r"\ben direct\b|live viewing)",
    re.I,
)
# Tags AlloCiné d'événement sur la séance (Showtime.Event.Premier = avant-première, traité à part)
_EVENEMENTS_TAGS = {"Showtime.Event.Premier"}


def detecter_speciales(film: dict, seance: dict, debut: datetime, date_sortie_fr: date | None,
                       seuil_rediff_mois: int = 12) -> tuple[list[str], str | None]:
    """Renvoie (tags parmi preview/rediff/evenement, libellé d'événement éventuel).

    film    : sortie de allocine.film_depuis_allocine (titre, type, dates_ressortie, patrimoine…)
    seance  : sortie de allocine.seance_depuis_allocine (is_preview, tags…)
    date_sortie_fr : date de 1re sortie salle en France (TMDB ou AlloCiné, la plus ancienne)
    """
    tags_seance = seance.get("tags") or []
    titre = film.get("titre") or ""
    jour = debut.date()
    resultat: list[str] = []
    libelle: str | None = None

    # --- #preview : drapeau AlloCiné, libellé, ou séance avant la date de sortie française
    if (
        seance.get("is_preview")
        or "Showtime.Event.Premier" in tags_seance
        or any("Avantpremiere" in t for t in tags_seance)
        or _RE_PREVIEW.search(titre)
        or (date_sortie_fr is not None and jour < date_sortie_fr)
    ):
        resultat.append("preview")

    # --- #rediff : sortie initiale > N mois avant la séance, ressortie AlloCiné, ou mention dans le titre
    est_rediff = False
    if date_sortie_fr is not None and date_sortie_fr < _moins_mois(jour, seuil_rediff_mois):
        est_rediff = True
    if any(d <= jour for d in film.get("dates_ressortie") or []):
        est_rediff = True
    if _RE_REDIFF.search(titre):
        est_rediff = True
    if est_rediff and "preview" not in resultat:
        resultat.append("rediff")

    # --- #evenement : type AlloCiné SPECIAL_EVENT, tag Showtime.Event.*, ou mention dans le titre
    autres_evt = [t for t in tags_seance if t.startswith("Showtime.Event.") and t not in _EVENEMENTS_TAGS]
    m = _RE_EVENEMENT.search(titre)
    if film.get("type") == "SPECIAL_EVENT":
        libelle = "Événement spécial"
    if autres_evt:
        libelle = _libelle_depuis_tag(autres_evt[0])
    if m:
        libelle = _capitaliser(m.group(1).lower())
    if libelle:
        resultat.append("evenement")
    return resultat, libelle


def _libelle_depuis_tag(tag: str) -> str:
    # « Showtime.Event.CineDebat » -> « Cine Debat »
    brut = tag.rsplit(".", 1)[-1]
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", brut)


def _capitaliser(texte: str) -> str:
    texte = texte.strip()
    return texte[:1].upper() + texte[1:]


def _moins_mois(jour: date, mois: int) -> date:
    annee, m = jour.year, jour.month - mois
    while m <= 0:
        m += 12
        annee -= 1
    # 29-31 : se rabattre sur le dernier jour valide du mois
    for j in (jour.day, 30, 29, 28):
        try:
            return date(annee, m, j)
        except ValueError:
            continue
    return date(annee, m, 28)


# --------------------------------------------------------------------------- identifiants & textes

def id_seance(cinema: str, film_cle: str, debut_iso: str) -> str:
    """Identifiant stable : hash(cinéma + film + début)."""
    return hashlib.sha1(f"{cinema}|{film_cle}|{debut_iso}".encode()).hexdigest()[:12]


def normaliser_titre(titre: str | None) -> str:
    """Minuscules, sans accents ni ponctuation, espaces simplifiés."""
    t = _sans_accents((titre or "").lower()).replace("&", " et ")
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


_JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]


def texte_jour_heure(dt: datetime) -> str:
    """« sam. 19/12 13:45 »."""
    return f"{_JOURS[dt.weekday()]} {dt:%d/%m %H:%M}"
