"""Client HTTP minimal (bibliothèque standard) : retries, backoff exponentiel, pause, timeout."""
from __future__ import annotations

import json
import logging
import random
import time
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger(__name__)


class ErreurHttp(Exception):
    """Échec définitif d'une requête (après tous les essais)."""


class ClientHttp:
    def __init__(self, reseau: dict, pause: bool = True):
        self.timeout = float(reseau.get("timeout_s", 20))
        self.max_essais = int(reseau.get("max_essais", 4))
        self.pause_min = float(reseau.get("pause_min_s", 1.0))
        self.pause_max = float(reseau.get("pause_max_s", 2.0))
        self.user_agent = reseau.get("user_agent", "Mozilla/5.0")
        self.pause_active = pause
        self.nb_requetes = 0

    def pause(self) -> None:
        if self.pause_active:
            time.sleep(random.uniform(self.pause_min, self.pause_max))

    def get_json(self, url: str, params: dict | None = None, headers: dict | None = None) -> dict:
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        entetes = {
            "User-Agent": self.user_agent,
            "Accept": "application/json",
            "Accept-Language": "fr-FR,fr;q=0.9",
            **(headers or {}),
        }
        derniere: Exception | None = None
        for essai in range(self.max_essais):
            try:
                self.nb_requetes += 1
                req = urllib.request.Request(url, headers=entetes)
                with urllib.request.urlopen(req, timeout=self.timeout) as rep:
                    return json.loads(rep.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                derniere = exc
                # 4xx (hors 429) : inutile de réessayer
                if 400 <= exc.code < 500 and exc.code != 429:
                    break
            except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as exc:
                derniere = exc
            if essai + 1 < self.max_essais:
                attente = 2**essai + random.uniform(0, 0.5)
                log.warning("Essai %d/%d échoué (%s) — nouvel essai dans %.1f s",
                            essai + 1, self.max_essais, _sans_secret(derniere), attente)
                time.sleep(attente)
        raise ErreurHttp(f"Échec définitif : {_sans_secret(derniere)}")


def _sans_secret(exc: Exception | None) -> str:
    """Message d'erreur sans paramètre api_key éventuel."""
    texte = str(exc)
    if "api_key=" in texte:
        texte = texte.split("api_key=")[0] + "api_key=***"
    return texte
