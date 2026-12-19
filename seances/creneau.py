"""Filtre heure d'été / hiver pour les crons GitHub (toujours en UTC).

Chaque horaire de Paris est déclaré deux fois dans update.yml (variante été UTC+2 et
variante hiver UTC+1). Ce module décide si le cron qui a déclenché le run correspond
au décalage actuel de Paris ; sinon, le run « jumeau » s'arrête.

On raisonne sur le cron déclencheur (github.event.schedule) et non sur l'heure
courante : les crons GitHub partent souvent avec plusieurs minutes de retard.

Usage : python -m seances.creneau "7 6 * * *"   -> code retour 0 (lancer) ou 1 (ignorer)
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
# Heures locales voulues : tous les jours 8 h et 13 h, le mercredi 10 h
HEURES_LOCALES = {8, 13, 10}


def doit_lancer(cron: str, maintenant_utc: datetime | None = None) -> bool:
    if not cron or not cron.strip():
        return True  # lancement manuel ou push : pas de filtre
    champs = cron.split()
    minute, heure_utc = int(champs[0]), int(champs[1])
    maintenant_utc = maintenant_utc or datetime.now(timezone.utc)
    # Décalage de Paris à l'heure théorique du cron (le jour du run)
    theorique = maintenant_utc.replace(hour=heure_utc, minute=minute, second=0, microsecond=0)
    decalage_h = int(theorique.astimezone(PARIS).utcoffset().total_seconds() // 3600)
    return (heure_utc + decalage_h) % 24 in HEURES_LOCALES


if __name__ == "__main__":
    cron = sys.argv[1] if len(sys.argv) > 1 else ""
    ok = doit_lancer(cron)
    print(f"Cron « {cron or '(aucun)'} » : {'lancement' if ok else 'ignoré (variante de l’autre saison)'}")
    sys.exit(0 if ok else 1)
