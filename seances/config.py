"""Chargement de config.toml."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

RACINE = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Cinema:
    cle: str
    nom: str
    ville: str
    code_allocine: str
    cinepass: bool


@dataclass
class Config:
    horizon_jours: int
    marge_fin_min: int
    fuseau: ZoneInfo
    fichier_sortie: Path
    fichier_cache_tmdb: Path
    fichier_overrides_tmdb: Path
    seuil_rediff_mois: int
    tranches: dict[str, tuple[int, int]]
    nuit_jusqua: int
    reseau: dict
    tmdb: dict
    cinemas: list[Cinema] = field(default_factory=list)

    def cinema(self, cle: str) -> Cinema:
        return next(c for c in self.cinemas if c.cle == cle)


def charger_config(chemin: Path | None = None) -> Config:
    chemin = chemin or RACINE / "config.toml"
    brut = tomllib.loads(chemin.read_text(encoding="utf-8"))
    g = brut["general"]
    tr = dict(brut["tranches"])
    nuit_jusqua = int(tr.pop("nuit_jusqua", 0))
    return Config(
        horizon_jours=int(g["horizon_jours"]),
        marge_fin_min=int(g["marge_fin_min"]),
        fuseau=ZoneInfo(g["fuseau"]),
        fichier_sortie=RACINE / g["fichier_sortie"],
        fichier_cache_tmdb=RACINE / g["fichier_cache_tmdb"],
        fichier_overrides_tmdb=RACINE / g["fichier_overrides_tmdb"],
        seuil_rediff_mois=int(g["seuil_rediff_mois"]),
        tranches={k: (int(v[0]), int(v[1])) for k, v in tr.items()},
        nuit_jusqua=nuit_jusqua,
        reseau=brut["reseau"],
        tmdb=brut["tmdb"],
        cinemas=[Cinema(**c) for c in brut["cinemas"]],
    )
