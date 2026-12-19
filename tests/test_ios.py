"""Tests du regroupement iOS (seances_speciales) et de la conservation des données."""
from seances.sortie import construire_seances_speciales, fusionner_donnees_conservees


def _s(debut, tags=(), evenement=None, version="VO", detail="VOSTFR", fin="23:00"):
    return {"id": debut, "debut": f"2026-12-{debut}:00+01:00", "fin_estimee": f"2026-12-{debut[:2]}T{fin}:00+01:00",
            "version": version, "version_detail": detail, "tags": list(tags), "evenement": evenement}


def _film(tmdb_id, seances, titre="Casablanca"):
    return {"cle": f"tmdb{tmdb_id}" if tmdb_id else "ac1", "tmdb_id": tmdb_id, "titre": titre,
            "letterboxd": f"https://letterboxd.com/tmdb/{tmdb_id}/" if tmdb_id else None, "seances": seances}


def test_regroupement_par_film_et_cinema(cfg):
    films = {"f": _film(289, {
        "cinematographe": [_s("19T20:45", ["rediff"]), _s("21T14:00"), _s("22T18:30", ["rediff"], "Ciné-club"),
                           _s("23T20:00", ["rediff"])],
        "katorza": [_s("20T16:00", ["rediff"])],
        "pathe_nantes": [_s("20T16:00")],  # aucune séance spéciale -> pas d'entrée
    })}
    res = construire_seances_speciales(films, cfg)
    assert [r["cle"] for r in res] == ["tmdb289-cinematographe", "tmdb289-katorza"]
    cine = res[0]
    assert cine["letterboxd"] == "https://letterboxd.com/tmdb/289/"
    assert cine["tags"] == ["#rediff"]
    assert cine["evenement"] == "Ciné-club"
    assert cine["prochaine"]["debut"] == "2026-12-19T20:45:00+01:00"
    assert cine["prochaine"]["debut_texte"] == "sam. 19/12 20:45"
    assert cine["prochaine"]["fin_texte"] == "23:00"
    # seules les autres séances SPÉCIALES de cette salle sont listées
    assert cine["autres_seances"] == ["mar. 22/12 18:30 (VOSTFR)", "mer. 23/12 20:00 (VOSTFR)"]
    assert cine["tags_noms"] == ["rediff"]
    assert cine["notes"].splitlines() == [
        "Le Cinématographe — Fin estimée : 23:00",
        "Ciné-club",
        "Séance : sam. 19/12 20:45 (VOSTFR)",
        "Autres séances : mar. 22/12 18:30 (VOSTFR), mer. 23/12 20:00 (VOSTFR)",
        "Clé : tmdb289-cinematographe",
    ]


def test_notes_changent_si_prochaine_seance_change(cfg):
    avant = construire_seances_speciales({"f": _film(1, {"katorza": [_s("19T20:00", ["preview"])]})}, cfg)
    apres = construire_seances_speciales({"f": _film(1, {"katorza": [_s("19T21:00", ["preview"])]})}, cfg)
    assert avant[0]["notes"] != apres[0]["notes"]


def test_fichier_ios_leger(cfg):
    from seances.sortie import construire_ios
    doc = {"version_schema": 1, "mis_a_jour": "x", "seances_speciales": [{"cle": "a"}],
           "films": [_film(289, {}, "Casablanca"), _film(None, {}, "Inconnu"), _film(7, {}, "Avatar")]}
    ios = construire_ios(doc)
    assert [x["titre"] for x in ios["a_l_affiche"]] == ["Avatar", "Casablanca"]
    assert ios["ids_a_l_affiche"] == ",7,289,"
    assert ios["seances_speciales"] == [{"cle": "a"}]


def test_tags_cumules(cfg):
    films = {"f": _film(1, {"katorza": [_s("19T20:00", ["preview"]), _s("20T20:00", ["evenement"], "Rencontre avec")]})}
    res = construire_seances_speciales(films, cfg)
    assert res[0]["tags"] == ["#preview", "#evenement"]


def test_film_sans_tmdb_exclu(cfg):
    films = {"f": _film(None, {"katorza": [_s("19T20:00", ["preview"])]})}
    assert construire_seances_speciales(films, cfg) == []


def test_fin_inconnue(cfg):
    s = _s("19T20:00", ["preview"])
    s["fin_estimee"] = None
    res = construire_seances_speciales({"f": _film(1, {"katorza": [s]})}, cfg)
    assert res[0]["prochaine"]["fin_texte"] is None
    assert "Fin estimée : inconnue" in res[0]["notes"]


def test_donnees_conservees_si_echec(paris):
    precedent = {"films": [
        {"cle": "tmdb1", "titre": "A", "a_seance_vo": True,
         "seances": {"katorza": [_s("18T20:00"), _s("20T20:00", version="VF", detail="VF")],
                     "pathe_nantes": [_s("20T21:00")]}},
    ]}
    films = {}
    n = fusionner_donnees_conservees(films, precedent, "katorza", paris("2026-12-19T08:00:00"))
    assert n == 1  # la séance du 18 est passée
    assert list(films["tmdb1"]["seances"]) == ["katorza"]  # les autres salles ne sont pas réinjectées
    assert films["tmdb1"]["a_seance_vo"] is False


def test_donnees_conservees_film_existant(paris):
    precedent = {"films": [{"cle": "tmdb1", "titre": "A", "seances": {"katorza": [_s("20T20:00")]}}]}
    films = {"tmdb1": {"cle": "tmdb1", "titre": "A", "a_seance_vo": False,
                       "seances": {"pathe_nantes": [_s("20T21:00", version="VF", detail="VF")]}}}
    fusionner_donnees_conservees(films, precedent, "katorza", paris("2026-12-19T08:00:00"))
    assert set(films["tmdb1"]["seances"]) == {"pathe_nantes", "katorza"}
    assert films["tmdb1"]["a_seance_vo"] is True
