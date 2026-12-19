"""Assemblage du JSON final : films, séances, statut des sources, section iOS."""
from __future__ import annotations

from datetime import date, datetime

from . import VERSION_SCHEMA
from .allocine import film_depuis_allocine, seance_depuis_allocine
from .config import Config
from .regles import (detecter_speciales, determiner_version, fin_estimee, formats_lisibles,
                     id_seance, texte_jour_heure, tranche_horaire)

LETTERBOXD = "https://letterboxd.com/tmdb/{}/"


def _d(texte) -> date | None:
    if isinstance(texte, date):
        return texte
    try:
        return date.fromisoformat(str(texte)[:10]) if texte else None
    except ValueError:
        return None


def construire_films(cfg: Config, brut_par_cinema: dict[str, list[dict]], tmdb, maintenant: datetime
                     ) -> tuple[dict[str, dict], list[dict]]:
    """Transforme les entrées brutes AlloCiné en films enrichis {cle: film}.

    Les séances déjà commencées (début < maintenant) sont ignorées.
    """
    films: dict[str, dict] = {}
    non_identifies: dict[int, dict] = {}
    infos_ac: dict[int, dict] = {}
    correspondance: dict[int, int | None] = {}

    for cinema_cle, entrees in brut_par_cinema.items():
        cinema = cfg.cinema(cinema_cle)
        for e in entrees:
            ac_id = e["movie"].get("internalId")
            if ac_id not in infos_ac:
                infos_ac[ac_id] = film_depuis_allocine(e["movie"])
                tid, ni = tmdb.identifier(infos_ac[ac_id])
                correspondance[ac_id] = tid
                if ni:
                    non_identifies[ac_id] = ni
            f_ac = infos_ac[ac_id]
            tid = correspondance[ac_id]
            fiche = tmdb.details(tid) if tid else None
            cle = f"tmdb{tid}" if tid else f"ac{ac_id}"

            if cle not in films:
                # Date de sortie FR : AlloCiné en priorité (source française ; TMDB y mêle parfois
                # des sorties festival « limitées »), TMDB en secours.
                date_sortie = f_ac["date_sortie_fr"] or _d((fiche or {}).get("date_sortie_fr"))
                dates = [date_sortie] if date_sortie else []
                films[cle] = {
                    "cle": cle,
                    "tmdb_id": tid,
                    "allocine_id": ac_id,
                    "titre": f_ac["titre"] or (fiche or {}).get("titre"),
                    "titre_original": (fiche or {}).get("titre_original") or f_ac["titre_original"],
                    "annee": f_ac["annee"],
                    "duree_min": (fiche or {}).get("duree_min") or f_ac["duree_min"],
                    "date_sortie_fr": min(dates).isoformat() if dates else None,
                    "affiche": (fiche or {}).get("affiche") or f_ac["affiche"],
                    "synopsis": (fiche or {}).get("synopsis") or f_ac["synopsis"],
                    "letterboxd": LETTERBOXD.format(tid) if tid else None,
                    "a_seance_vo": False,
                    "seances": {},
                    "_infos_ac": f_ac,
                }
            film = films[cle]

            s = seance_depuis_allocine(e["groupe"], e["seance"])
            if not s["debut_local"]:
                continue
            debut = datetime.fromisoformat(s["debut_local"]).replace(tzinfo=cfg.fuseau)
            if debut < maintenant:
                continue
            version, detail = determiner_version(s["groupe"], s["diffusion"], s["tags"], f_ac["langues"])
            tags, libelle = detecter_speciales(f_ac, s, debut, _d(film["date_sortie_fr"]), cfg.seuil_rediff_mois)
            fin = fin_estimee(debut, film["duree_min"], cfg.marge_fin_min)
            debut_iso = debut.isoformat(timespec="seconds")
            liste = film["seances"].setdefault(cinema_cle, [])
            sid = id_seance(cinema_cle, f"ac{ac_id}", debut_iso + detail)
            if any(x["id"] == sid for x in liste):
                continue  # doublon (même séance listée deux fois)
            liste.append({
                "id": sid,
                "debut": debut_iso,
                "fin_estimee": fin.isoformat(timespec="seconds") if fin else None,
                "version": version,
                "version_detail": detail,
                "tranche": tranche_horaire(debut, cfg.tranches, cfg.nuit_jusqua),
                "tags": tags,
                "evenement": libelle,
                "formats": formats_lisibles(s["tags"]),
                "cinepass": cinema.cinepass,
                "reservation": s["reservation"],
            })
            if version == "VO":
                film["a_seance_vo"] = True

    for f in films.values():
        f.pop("_infos_ac", None)
        for liste in f["seances"].values():
            liste.sort(key=lambda x: x["debut"])
    return films, list(non_identifies.values())


def fusionner_donnees_conservees(films: dict[str, dict], precedent: dict | None, cinema_cle: str,
                                 maintenant: datetime) -> int:
    """Réinjecte les séances futures d'une salle en échec depuis le JSON précédent.

    Renvoie le nombre de séances conservées.
    """
    if not precedent:
        return 0
    n = 0
    for ancien in precedent.get("films") or []:
        seances = [s for s in (ancien.get("seances") or {}).get(cinema_cle, [])
                   if datetime.fromisoformat(s["debut"]) >= maintenant]
        if not seances:
            continue
        cle = ancien["cle"]
        if cle not in films:
            films[cle] = {**ancien, "seances": {}, "a_seance_vo": False}
        films[cle]["seances"][cinema_cle] = seances
        if any(s["version"] == "VO" for s in seances):
            films[cle]["a_seance_vo"] = True
        n += len(seances)
    return n


def construire_seances_speciales(films: dict[str, dict], cfg: Config) -> list[dict]:
    """Section iOS : une entrée par film (identifié TMDB) et par cinéma ayant des séances spéciales."""
    sortie = []
    for film in films.values():
        if not film.get("tmdb_id"):
            continue
        for cinema_cle, seances in film["seances"].items():
            speciales = [s for s in seances if s["tags"]]
            if not speciales:
                continue
            cinema = cfg.cinema(cinema_cle)
            prochaine, autres = speciales[0], speciales[1:]
            debut = datetime.fromisoformat(prochaine["debut"])
            fin = datetime.fromisoformat(prochaine["fin_estimee"]) if prochaine["fin_estimee"] else None
            tags = []
            for s in speciales:
                for t in s["tags"]:
                    if f"#{t}" not in tags:
                        tags.append(f"#{t}")
            libelle = next((s["evenement"] for s in speciales if s["evenement"]), None)
            cle = f"tmdb{film['tmdb_id']}-{cinema_cle}"
            autres_txt = [f"{texte_jour_heure(datetime.fromisoformat(s['debut']))} ({s['version_detail']})"
                          for s in autres]
            lignes = [f"{cinema.nom} — Fin estimée : {fin:%H:%M}" if fin else f"{cinema.nom} — Fin estimée : inconnue"]
            if libelle:
                lignes.append(libelle)
            # La ligne « Séance » change dès que la prochaine séance change : le raccourci
            # compare les notes pour savoir s'il faut mettre le rappel à jour.
            lignes.append(f"Séance : {texte_jour_heure(debut)} ({prochaine['version_detail']})")
            if autres_txt:
                lignes.append("Autres séances : " + ", ".join(autres_txt))
            lignes.append(f"Clé : {cle}")
            sortie.append({
                "cle": cle,
                "tmdb_id": film["tmdb_id"],
                "titre": film["titre"],
                "cinema": cinema_cle,
                "cinema_nom": cinema.nom,
                "letterboxd": film["letterboxd"],
                "tags": tags,
                "tags_noms": [t.lstrip("#") for t in tags],  # pour le paramètre Tags de Raccourcis
                "evenement": libelle,
                "prochaine": {
                    "id": prochaine["id"],
                    "debut": prochaine["debut"],
                    "fin_estimee": prochaine["fin_estimee"],
                    "debut_texte": texte_jour_heure(debut),
                    "fin_texte": f"{fin:%H:%M}" if fin else None,
                    "version": prochaine["version_detail"],
                },
                "autres_seances": autres_txt,
                "notes": "\n".join(lignes),
            })
    sortie.sort(key=lambda x: (x["prochaine"]["debut"], x["cle"]))
    return sortie


def construire_ios(doc: dict) -> dict:
    """Fichier léger pour les Raccourcis iOS (quelques dizaines de Ko au lieu de ~800 Ko).

    - seances_speciales : identique au JSON principal ;
    - a_l_affiche : films identifiés TMDB ayant au moins une séance à venir (toutes versions) ;
    - ids_a_l_affiche : « ,289,1170608, » — permet un test « contient ,ID, » sans boucle.
    """
    a_l_affiche = sorted(
        ({"tmdb_id": f["tmdb_id"], "titre": f["titre"]} for f in doc["films"] if f.get("tmdb_id")),
        key=lambda x: x["titre"].lower())
    return {
        "version_schema": doc["version_schema"],
        "mis_a_jour": doc["mis_a_jour"],
        "seances_speciales": doc["seances_speciales"],
        "a_l_affiche": a_l_affiche,
        "ids_a_l_affiche": "," + ",".join(str(x["tmdb_id"]) for x in a_l_affiche) + ",",
    }


def assembler(cfg: Config, films: dict[str, dict], non_identifies: list[dict], statut_sources: dict,
              maintenant: datetime, exemple: bool = False) -> dict:
    liste = sorted(films.values(), key=lambda f: (f["titre"] or "").lower())
    liste = [f for f in liste if any(f["seances"].values())]
    fin_horizon = maintenant.date().fromordinal(maintenant.date().toordinal() + cfg.horizon_jours - 1)
    doc = {
        "version_schema": VERSION_SCHEMA,
        "mis_a_jour": maintenant.isoformat(timespec="seconds"),
        "horizon": {"debut": maintenant.date().isoformat(), "fin": fin_horizon.isoformat()},
        "marge_fin_min": cfg.marge_fin_min,
        "statut_sources": statut_sources,
        "cinemas": {c.cle: {"nom": c.nom, "ville": c.ville, "code_allocine": c.code_allocine,
                            "cinepass": c.cinepass} for c in cfg.cinemas},
        "films": liste,
        "non_identifies": sorted(non_identifies, key=lambda x: (x["titre"] or "").lower()),
        "seances_speciales": construire_seances_speciales({f["cle"]: f for f in liste}, cfg),
    }
    if exemple:
        doc["exemple"] = True
    return doc
