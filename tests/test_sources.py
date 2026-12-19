"""Tests de la collecte AlloCiné (lecteur simulé), de TMDB (sans réseau) et du créneau cron."""
import json
from datetime import date, datetime, timezone

import pytest

from fetch_showtimes import main
from seances.allocine import ErreurAllocine, collecter_salle, film_depuis_allocine
from seances.creneau import doit_lancer
from seances.http import ErreurHttp
from seances.tmdb import Tmdb, choisir


# ----------------------------------------------------------------- AlloCiné

def _page(films, total_pages=1):
    return {"error": False, "results": [{"movie": {"internalId": i, "title": f"F{i}"},
                                         "showtimes": {"original": [{"startsAt": "2026-12-19T20:00:00"}]}}
                                        for i in films],
            "pagination": {"totalPages": total_pages}}


def test_collecte_pagination_et_jours_vides():
    appels = []
    reponses = {
        "d-2026-12-19/p-1": _page([1, 2], 2),
        "d-2026-12-19/p-2": _page([3], 2),
        "d-2026-12-20/p-1": {"error": True, "message": "next.showtime.on", "nextDate": "2026-12-23"},
        "d-2026-12-23/p-1": {"error": True, "message": "no.showtime.error", "nextDate": None},
        "d-2026-12-24/p-1": _page([4]),
    }

    def lire(url):
        cle = "/".join(url.rstrip("/").split("/")[-2:])
        appels.append(cle)
        return reponses[cle]

    entrees = collecter_salle(lire, "P0052", date(2026, 12, 19), 6)
    assert [e["movie"]["internalId"] for e in entrees] == [1, 2, 3, 4]
    # les 21 et 22 sont sautés grâce à nextDate
    assert appels == ["d-2026-12-19/p-1", "d-2026-12-19/p-2", "d-2026-12-20/p-1", "d-2026-12-23/p-1",
                      "d-2026-12-24/p-1"]


def test_collecte_erreur_inconnue():
    with pytest.raises(ErreurAllocine):
        collecter_salle(lambda u: {"error": True, "message": "server.error"}, "P0052", date(2026, 12, 19), 1)


def test_collecte_format_modifie():
    with pytest.raises(ErreurAllocine):
        collecter_salle(lambda u: {"error": False, "items": []}, "P0052", date(2026, 12, 19), 1)


def test_collecte_erreur_reseau():
    def lire(url):
        raise ErreurHttp("timeout")
    with pytest.raises(ErreurAllocine):
        collecter_salle(lire, "P0052", date(2026, 12, 19), 1)


def test_film_depuis_allocine_dates():
    m = {"internalId": 5, "title": "Le Quai des brumes", "runtime": "1h 31min", "data": {"productionYear": 1938},
         "releases": [
             {"name": "ReRelease", "releaseDate": {"date": "2025-12-17"},
              "releaseTags": {"tagTypes": ["THEATER"], "tagFlags": ["RERUN"]}},
             {"name": "Released", "releaseDate": {"date": "1938-05-18"}, "releaseTags": {"tagTypes": ["THEATER"]}},
             {"name": "Vod", "releaseDate": {"date": "2020-01-01"}, "releaseTags": {"tagTypes": ["ONLINE"]}},
             {"name": "Released", "releaseDate": {"date": "1990-01-01"}, "releaseTags": None},
         ]}
    f = film_depuis_allocine(m)
    assert f["date_sortie_fr"] == date(1938, 5, 18)
    assert f["dates_ressortie"] == [date(2025, 12, 17)]
    assert f["duree_min"] == 91


# ----------------------------------------------------------------- TMDB

FILM = {"allocine_id": 42, "titre": "Le Quai des brumes", "titre_original": "Le Quai des brumes", "annee": 1938}


def test_choisir_ok():
    statut, c, _ = choisir(FILM, [{"id": 1, "title": "Le Quai des brumes", "release_date": "1938-05-18"},
                                  {"id": 2, "title": "Quai des Orfèvres", "release_date": "1947-10-03"}], 0.8, 0.1)
    assert statut == "ok" and c["id"] == 1


def test_choisir_ambigu_remake_meme_annee():
    statut, c, _ = choisir({"titre": "Heat", "annee": 1995},
                           [{"id": 1, "title": "Heat", "release_date": "1995-12-15"},
                            {"id": 2, "title": "Heat", "release_date": "1995-01-01"}], 0.8, 0.1)
    assert statut == "ambigu" and c is None


def test_choisir_annee_differente_rejetee():
    statut, _, _ = choisir({"titre": "Heat", "annee": 1995},
                           [{"id": 2, "title": "Heat", "release_date": "2013-01-01"}], 0.8, 0.1)
    assert statut == "aucun"


class HttpInterdit:
    def get_json(self, *a, **k):
        raise AssertionError("TMDB ne doit pas être interrogé")


def _tmdb(tmp_path, cache=None, overrides=None, http=None, cle=None):
    (tmp_path / "c.json").write_text(json.dumps(cache or {}), encoding="utf-8")
    (tmp_path / "o.json").write_text(json.dumps(overrides or {}), encoding="utf-8")
    return Tmdb({"seuil_confiance": 0.8, "ecart_minimal": 0.1, "reessai_non_identifies_jours": 7},
                tmp_path / "c.json", tmp_path / "o.json", http=http, cle_api=cle,
                maintenant=datetime(2026, 12, 19, tzinfo=timezone.utc))


def test_override_prioritaire(tmp_path):
    t = _tmdb(tmp_path, cache={"correspondances": {"42": {"tmdb_id": 1}}},
              overrides={"_commentaire": "x", "Le Quai des brumes": 999}, http=HttpInterdit(), cle="k")
    assert t.identifier(FILM) == (999, None)


def test_cache_jamais_reinterroge(tmp_path):
    t = _tmdb(tmp_path, cache={"correspondances": {"42": {"tmdb_id": 7}}, "films": {"7": {"id": 7}}},
              http=HttpInterdit(), cle="k")
    assert t.identifier(FILM) == (7, None)
    assert t.details(7) == {"id": 7}


def test_non_identifie_recent_pas_reessaye(tmp_path):
    t = _tmdb(tmp_path, cache={"correspondances": {"42": {"tmdb_id": None, "raison": "ambigu",
                                                          "le": "2026-12-15T00:00:00+00:00"}}},
              http=HttpInterdit(), cle="k")
    tid, ni = t.identifier(FILM)
    assert tid is None and ni["raison"] == "ambigu"


class HttpFaux:
    def __init__(self, resultats):
        self.resultats, self.appels = resultats, []

    def get_json(self, url, params=None, headers=None):
        self.appels.append((url, params, headers))
        return {"results": self.resultats}


def test_recherche_et_auth(tmp_path):
    http = HttpFaux([{"id": 5, "title": "Le Quai des brumes", "release_date": "1938-05-18"}])
    t = _tmdb(tmp_path, http=http, cle="eyJjeton")
    assert t.identifier(FILM) == (5, None)
    url, params, headers = http.appels[0]
    assert url.endswith("/search/movie") and params["primary_release_year"] == "1938"
    assert headers == {"Authorization": "Bearer eyJjeton"} and "api_key" not in params
    assert t.cache["correspondances"]["42"]["tmdb_id"] == 5


class HttpDurees:
    """Recherche -> 2 homonymes de même année ; /movie/{id} -> durée selon la table."""
    def __init__(self, durees):
        self.durees = durees

    def get_json(self, url, params=None, headers=None):
        if url.endswith("/search/movie"):
            return {"results": [{"id": i, "title": "King", "release_date": "2026-03-01"} for i in self.durees]}
        return {"id": int(url.rsplit("/", 1)[1]), "runtime": self.durees[int(url.rsplit("/", 1)[1])]}


def test_ambiguite_levee_par_duree(tmp_path):
    t = _tmdb(tmp_path, http=HttpDurees({10: 95, 11: 132}), cle="k")
    tid, ni = t.identifier({"allocine_id": 7, "titre": "King", "titre_original": "King", "annee": 2026,
                            "duree_min": 130})
    assert tid == 11 and ni is None
    assert t.cache["correspondances"]["7"]["methode"] == "original+annee+duree"


def test_ambiguite_maintenue_si_durees_proches(tmp_path):
    t = _tmdb(tmp_path, http=HttpDurees({10: 128, 11: 132}), cle="k")
    tid, ni = t.identifier({"allocine_id": 7, "titre": "King", "titre_original": "King", "annee": 2026,
                            "duree_min": 130})
    assert tid is None and ni["raison"].startswith("ambigu")


def test_ambiguite_maintenue_sans_duree(tmp_path):
    t = _tmdb(tmp_path, http=HttpDurees({10: 95, 11: 132}), cle="k")
    tid, _ = t.identifier({"allocine_id": 7, "titre": "King", "titre_original": "King", "annee": 2026})
    assert tid is None


def test_sans_cle_hors_ligne(tmp_path):
    t = _tmdb(tmp_path, http=HttpInterdit(), cle=None)
    tid, ni = t.identifier(FILM)
    assert tid is None and "non interrogé" in ni["raison"]


# ----------------------------------------------------------------- créneau cron (heure d'été / hiver)

@pytest.mark.parametrize("cron,quand,attendu", [
    ("7 7 * * *", "2026-12-19T07:20:00", True),    # hiver : 7 h UTC = 8 h Paris
    ("7 6 * * *", "2026-12-19T06:15:00", False),   # hiver : 6 h UTC = 7 h Paris -> ignoré
    ("7 6 * * *", "2026-07-01T06:40:00", True),    # été : 6 h UTC = 8 h Paris
    ("7 7 * * *", "2026-07-01T07:10:00", False),   # été : 7 h UTC = 9 h Paris -> ignoré
    ("7 12 * * *", "2026-12-19T12:50:00", True),   # hiver 13 h
    ("7 11 * * *", "2026-07-01T11:07:00", True),   # été 13 h
    ("7 9 * * 3", "2026-12-23T09:30:00", True),    # mercredi hiver 10 h
    ("7 8 * * 3", "2026-12-23T08:30:00", False),   # mercredi : variante été ignorée en hiver
    ("7 6 * * *", "2026-12-19T07:05:00", False),   # cron été parti en retard : toujours ignoré
    ("", "2026-12-19T15:00:00", True),             # lancement manuel
])
def test_creneau(cron, quand, attendu):
    assert doit_lancer(cron, datetime.fromisoformat(quand).replace(tzinfo=timezone.utc)) is attendu


# ----------------------------------------------------------------- bout en bout (--dry-run)

def test_dry_run_bout_en_bout(tmp_path):
    sortie = tmp_path / "s.json"
    assert main(["--dry-run", "--sortie", str(sortie)]) == 0
    doc = json.loads(sortie.read_text(encoding="utf-8"))
    assert doc["exemple"] is True
    assert set(doc["statut_sources"]) == set(doc["cinemas"]) and len(doc["cinemas"]) == 7
    assert all(s["statut"] == "ok" for s in doc["statut_sources"].values())
    assert "grand_ecran_chapelle" in doc["cinemas"]
    ids = [s["id"] for f in doc["films"] for l in f["seances"].values() for s in l]
    assert len(ids) == len(set(ids))
    for f in doc["films"]:
        for liste in f["seances"].values():
            for s in liste:
                assert s["debut"].endswith(("+01:00", "+02:00"))
    for sp in doc["seances_speciales"]:
        assert sp["cle"] == f"tmdb{sp['tmdb_id']}-{sp['cinema']}"
        assert sp["notes"].endswith(f"Clé : {sp['cle']}")
