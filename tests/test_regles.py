"""Tests des règles métier : durée, heure de fin, VO/VF, tranches, séances spéciales."""
from datetime import date

import pytest

from seances.regles import (detecter_speciales, determiner_version, fin_estimee, id_seance,
                            normaliser_titre, parse_duree, texte_jour_heure, tranche_horaire)


# ----------------------------------------------------------------- durée et heure de fin

@pytest.mark.parametrize("texte,attendu", [
    ("2h 40min", 160), ("1h 05min", 65), ("0h 30min", 30), ("45min", 45), ("2h", 120),
    ("0h 0min", None), ("", None), (None, None), ("n/c", None),
])
def test_parse_duree(texte, attendu):
    assert parse_duree(texte) == attendu


def test_fin_estimee_marge_par_defaut(paris, cfg):
    debut = paris("2026-12-19T13:45:00")
    assert fin_estimee(debut, 160, cfg.marge_fin_min).strftime("%H:%M") == "16:40"


def test_fin_estimee_passe_minuit(paris):
    fin = fin_estimee(paris("2026-12-19T22:30:00"), 120, 15)
    assert fin.isoformat() == "2026-12-20T00:45:00+01:00"


def test_fin_estimee_duree_inconnue(paris):
    assert fin_estimee(paris("2026-12-19T22:30:00"), None, 15) is None


def test_fin_estimee_changement_heure(paris):
    # Nuit du passage à l'heure d'été (29/03/2026) : l'arithmétique reste en heure murale
    fin = fin_estimee(paris("2026-03-28T23:00:00"), 120, 15)
    assert fin.strftime("%d %H:%M") == "29 01:15"


# ----------------------------------------------------------------- VO / VF

@pytest.mark.parametrize("groupe,diffusion,tags,langues,attendu", [
    ("original_st", "ORIGINAL", ["Showtime.Accessibility.Subtitled"], ["ENGLISH"], ("VO", "VOSTFR")),
    ("original", "ORIGINAL", ["Localization.Version.Original"], ["SPANISH"], ("VO", "VO")),
    ("multiple", "LOCAL", ["Localization.Language.French"], ["FRENCH"], ("VO", "VO française")),
    ("multiple", "DUBBED", ["Showtime.Accessibility.Dubbed"], ["ENGLISH"], ("VF", "VF")),
    ("multiple_sme", "LOCAL", [], ["FRENCH"], ("VO", "VO française (SME)")),
    ("multiple", "DUBBED", [], ["SILENT"], ("VO", "Muet")),
    ("multiple", None, ["Localization.Version.Original"], [], ("VO", "VO")),
    ("multiple", "INCONNU", [], [], ("VF", "VF")),
])
def test_determiner_version(groupe, diffusion, tags, langues, attendu):
    assert determiner_version(groupe, diffusion, tags, langues) == attendu


# ----------------------------------------------------------------- tranches horaires

@pytest.mark.parametrize("heure,attendu", [
    ("10:30", "matin"), ("11:59", "matin"), ("12:00", "apres_midi"), ("17:59", "apres_midi"),
    ("18:00", "soiree"), ("21:59", "soiree"), ("22:00", "nuit"), ("23:45", "nuit"), ("00:30", "nuit"),
])
def test_tranche_horaire(cfg, paris, heure, attendu):
    assert tranche_horaire(paris(f"2026-12-19T{heure}:00"), cfg.tranches, cfg.nuit_jusqua) == attendu


# ----------------------------------------------------------------- séances spéciales

def _film(**kw):
    base = {"titre": "Un film", "type": "FEATURE_FILM", "dates_ressortie": [], "patrimoine": False}
    return {**base, **kw}


def _seance(**kw):
    return {"is_preview": False, "tags": [], **kw}


JOUR = "2026-12-19T20:00:00"


def test_seance_normale(paris):
    assert detecter_speciales(_film(), _seance(), paris(JOUR), date(2026, 12, 10)) == ([], None)


def test_preview_drapeau_allocine(paris):
    tags, _ = detecter_speciales(_film(), _seance(is_preview=True), paris(JOUR), None)
    assert tags == ["preview"]


def test_preview_tag_premier(paris):
    tags, _ = detecter_speciales(_film(), _seance(tags=["Showtime.Event.Premier"]), paris(JOUR), None)
    assert tags == ["preview"]


def test_preview_avant_date_de_sortie(paris):
    tags, _ = detecter_speciales(_film(), _seance(), paris(JOUR), date(2027, 1, 7))
    assert tags == ["preview"]


def test_preview_libelle_titre(paris):
    tags, _ = detecter_speciales(_film(titre="Avant-première : Truc"), _seance(), paris(JOUR), None)
    assert "preview" in tags


def test_rediff_sortie_ancienne(paris):
    tags, _ = detecter_speciales(_film(), _seance(), paris(JOUR), date(1938, 5, 18))
    assert tags == ["rediff"]


def test_rediff_limite_12_mois(paris):
    # Sortie 11 mois avant : pas de rediff ; 13 mois avant : rediff
    assert detecter_speciales(_film(), _seance(), paris(JOUR), date(2026, 1, 19))[0] == []
    assert detecter_speciales(_film(), _seance(), paris(JOUR), date(2025, 11, 18))[0] == ["rediff"]


def test_rediff_ressortie_allocine(paris):
    film = _film(dates_ressortie=[date(2026, 12, 11)])
    tags, _ = detecter_speciales(film, _seance(), paris(JOUR), date(2026, 6, 1))
    assert tags == ["rediff"]


def test_rediff_mention_titre(paris):
    tags, _ = detecter_speciales(_film(titre="Le Guépard (version restaurée)"), _seance(), paris(JOUR), None)
    assert tags == ["rediff"]


def test_evenement_type_special_event(paris):
    film = _film(titre="Concert retransmis", type="SPECIAL_EVENT")
    tags, libelle = detecter_speciales(film, _seance(), paris(JOUR), date(2026, 12, 1))
    assert tags == ["evenement"] and libelle == "Événement spécial"


@pytest.mark.parametrize("titre,libelle", [
    ("Ciné-débat : Les Glaneurs et la glaneuse", "Ciné-débat"),
    ("Nosferatu - ciné-concert", "Ciné-concert"),
    ("Les Neiges du Kilimandjaro + débat", "+ débat"),
    ("Soirée spéciale Miyazaki", "Soirée spéciale"),
    ("BTS WORLD TOUR : LIVE VIEWING", "Live viewing"),
])
def test_evenement_libelle(paris, titre, libelle):
    tags, lib = detecter_speciales(_film(titre=titre), _seance(), paris(JOUR), date(2026, 12, 1))
    assert "evenement" in tags and lib == libelle


@pytest.mark.parametrize("titre", ["Rencontres du troisième type", "La Nuit du 12", "Le Fantôme de l'Opéra",
                                   "Le Débat"])
def test_pas_de_faux_evenement(paris, titre):
    tags, lib = detecter_speciales(_film(titre=titre), _seance(), paris(JOUR), date(2026, 12, 1))
    assert "evenement" not in tags and lib is None


def test_evenement_et_rediff_cumulables(paris):
    film = _film(titre="Ciné-club : Casablanca")
    tags, _ = detecter_speciales(film, _seance(), paris(JOUR), date(1947, 1, 1))
    assert tags == ["rediff", "evenement"]


# ----------------------------------------------------------------- identifiants et textes

def test_id_seance_stable():
    a = id_seance("katorza", "ac123", "2026-12-19T20:00:00+01:00")
    assert a == id_seance("katorza", "ac123", "2026-12-19T20:00:00+01:00")
    assert a != id_seance("katorza", "ac123", "2026-12-19T20:15:00+01:00")
    assert len(a) == 12


def test_normaliser_titre():
    assert normaliser_titre("L'Été dernier !") == "l ete dernier"
    assert normaliser_titre("Fast & Furious") == "fast et furious"


def test_texte_jour_heure(paris):
    assert texte_jour_heure(paris("2026-12-19T13:45:00")) == "sam. 19/12 13:45"
