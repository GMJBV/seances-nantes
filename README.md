# Séances Nantes × liste « Grand Écran »

Système perso, gratuit et automatisé, qui :

1. récupère les séances de 7 cinémas de l'agglomération nantaise sur 14 jours (AlloCiné) ;
2. les enrichit avec TMDB (affiche, synopsis, durée, lien Letterboxd) ;
3. publie `data/nantes_seances.json` et une page web sur GitHub Pages ;
4. alimente des Raccourcis iOS qui croisent tout ça avec la liste Rappels « Grand Écran » (voir `docs/raccourcis.md`, écrit pour un iPhone en anglais).

Le dépôt ne contient **aucune donnée personnelle** : la watchlist reste sur le téléphone.

| Cinéma | Clé | Code AlloCiné |
|---|---|---|
| Pathé Nantes | `pathe_nantes` | P0196 |
| Pathé Atlantis (Saint-Herblain) | `pathe_atlantis` | P0667 |
| Katorza | `katorza` | P0052 |
| Cinéville Saint-Sébastien | `cineville_saint_sebastien` | P4024 |
| Ciné Pôle Sud (Basse-Goulaine) | `cine_pole_sud` | P5385 |
| Grand Écran (La Chapelle-sur-Erdre) | `grand_ecran_chapelle` | W4424 |
| Le Cinématographe | `cinematographe` | P1199 |

## Arborescence

```
config.toml                 cinémas, marge de fin, horizon, tranches horaires, réseau, seuils TMDB
fetch_showtimes.py          collecte -> TMDB -> data/nantes_seances.json (--dry-run pour tester hors ligne)
seances/                    code Python (allocine, tmdb, regles, sortie, creneau, http, config)
scripts/decouvrir_salles.py retrouve et valide les codes AlloCiné des salles
data/nantes_seances.json    données publiées (page web)
data/nantes_seances_ios.json version légère (~45 Ko) lue par les Raccourcis iOS
data/tmdb_cache.json        cache TMDB (commité, jamais réinterrogé)
data/tmdb_overrides.json    corrections manuelles « titre AlloCiné -> ID TMDB »
data/exemple_seances.json   données d'exemple (ID TMDB fictifs) produites par --dry-run
tests/                      tests pytest + réponses AlloCiné réelles enregistrées (fixtures)
site/                       page web (index.html, style.css, app.js)
.github/workflows/update.yml
docs/PLAN.md, docs/raccourcis.md
```

## Installation pas à pas

### 1. Clé TMDB (gratuite)

1. Crée un compte sur [themoviedb.org](https://www.themoviedb.org/), puis va dans *Paramètres → API* et demande une clé (usage personnel).
2. Note la **clé d'API (v3)** ou le **jeton d'accès en lecture** : le script accepte les deux. Le jeton commence par `eyJ…` et est envoyé en `Bearer`, la clé v3 en paramètre `api_key`.

### 2. Création du dépôt GitHub

1. Sur GitHub : *New repository*, nom au choix (ex. `seances-nantes`), **Public**, sans README (celui-ci suffit).
2. En local, depuis ce dossier :
   ```powershell
   git init -b main
   git add .
   git commit -m "Initialisation"
   git remote add origin https://github.com/<ton-compte>/seances-nantes.git
   git push -u origin main
   ```
   Le `.gitignore` exclut `.env` et `.venv/` : vérifie avec `git status` qu'aucun secret n'est ajouté.

### 3. Secret TMDB

*Settings → Secrets and variables → Actions → New repository secret*
- Nom : `TMDB_API_KEY`
- Valeur : ta clé ou ton jeton TMDB

### 4. Activer GitHub Pages

*Settings → Pages → Build and deployment → Source : **GitHub Actions***.

Le workflow déclare lui-même ses permissions (`contents: write` pour committer les données, `pages`/`id-token` pour déployer).

### 5. Premier lancement

*Actions → Mise à jour des séances → Run workflow*. Au bout de 3 à 5 minutes environ :
- un commit « Mise à jour des séances (…) » apparaît s'il y a du nouveau ;
- la page est en ligne à `https://<ton-compte>.github.io/seances-nantes/`, le JSON à `…/data/nantes_seances.json` ;
- dans le JSON, `statut_sources` doit afficher `"ok"` pour les 7 salles.

## Utilisation en local

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
copy .env.example .env      # puis colle ta clé TMDB dans .env
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python fetch_showtimes.py --dry-run       # hors ligne -> data/exemple_seances.json
.\.venv\Scripts\python fetch_showtimes.py                 # collecte réelle (~2 à 4 min)
.\.venv\Scripts\python fetch_showtimes.py --cinemas katorza --jours 2 --sortie essai.json
.\.venv\Scripts\python scripts\servir_local.py --port 8000
```

Le serveur local sert la page avec la même arborescence que GitHub Pages :
- `http://127.0.0.1:8000/` : données réelles ;
- `http://127.0.0.1:8000/?donnees=exemple` : données d'exemple ;
- `?watchlist=289,1170608` : ajoute des ID TMDB à la watchlist locale ;
- `?film=289` : affiche toutes les séances d'un seul film.

## La page web

- **Navigation :** jour par jour sur l'horizon, plus une vue « Semaine » (7 prochains jours). La page s'ouvre sur le premier jour qui a encore des séances. Les jours sans séance pour les filtres en cours sont grisés.
- **Version :** **VO par défaut**, VF ou Toutes, toujours visible en haut de page.
- **Filtres combinables :** cinémas (plusieurs au choix), tranche horaire, « Mes films », séances spéciales, CinéPass, plus une recherche par titre. Les filtres sont mémorisés.
- **Fiche film :** repliée, elle montre l'affiche, la durée, les étiquettes (Pathé Nantes, Cinématographe, avant-première, reprise, événement) et le nombre de séances. Un clic la déplie : horaires par cinéma avec heure de fin estimée, version et format, puis synopsis, lien Letterboxd et « Masquer ce film ». Un clic sur un horaire ouvre la réservation.
- **Masquer ce film :** le film est mémorisé dans le navigateur, avec un bouton « Annuler » pendant quelques secondes. « Films masqués (X) », dans les filtres, permet de le réafficher.
- **Watchlist :** `?watchlist=…` est fusionné avec la liste locale, active le filtre « Mes films », puis disparaît de l'URL. L'étoile ajoute ou retire un film.
- **Onglet resté ouvert :** au retour sur la page, les séances passées disparaissent et les données de plus de 30 minutes sont rechargées.
- **Polices :** Barlow, chargée depuis Google Fonts. Si elle est indisponible, la page utilise la police du système.
- **Données privées :** masquages, watchlist et filtres restent dans le `localStorage` du navigateur. Rien n'est envoyé ailleurs.

## Fonctionnement

### Horaires d'exécution et heure d'été

Les crons GitHub sont en **UTC**, alors qu'on veut 8 h et 13 h tous les jours, plus 10 h le mercredi, **heure de Paris**. Chaque horaire est donc déclaré deux fois : une variante été (UTC+2) et une variante hiver (UTC+1). La première étape (`python -m seances.creneau`) compare le cron déclencheur (`github.event.schedule`) au décalage réel de Paris, puis arrête la variante de l'autre saison.

On se fie au cron déclencheur plutôt qu'à l'heure courante parce que les crons GitHub partent souvent en retard : la documentation indique qu'ils peuvent être retardés, voire abandonnés, aux heures de forte charge, surtout en début d'heure. Pour la même raison, les crons sont à la minute 7. Un lancement manuel (`workflow_dispatch`) n'est jamais filtré.

### Robustesse

- **Requêtes :** 4 essais avec backoff exponentiel, pause de 1 à 2 s entre requêtes AlloCiné, timeout de 20 s, User-Agent de navigateur.
- **Panne d'une salle :** ses dernières séances connues (à venir) sont **conservées** et `statut_sources.<salle>.statut` vaut `echec_donnees_conservees`, avec le message d'erreur.
- **Panne de toutes les salles :** le script sort en erreur, le workflow échoue (notification GitHub) et rien n'est publié.
- **Jours vides :** AlloCiné indique le prochain jour programmé (`nextDate`), ce qui évite des requêtes inutiles.

### Règles métier (résumé)

- **VO** : VOSTFR, VO, films francophones (`LOCAL`) et films muets. **VF** : versions doublées. Un film sans aucune séance VO a `a_seance_vo: false` : le site le masque par défaut.
- **Date de sortie française** : celle d'AlloCiné en priorité, celle de TMDB en secours. TMDB compte parfois une projection en festival comme une sortie en France.
- **#preview** : drapeau AlloCiné `isPreview`, tag `Showtime.Event.Premier`, label « avant-première », ou séance antérieure à la date de sortie française.
- **#rediff** : sortie française initiale plus de 12 mois avant la séance, ressortie signalée par AlloCiné (`ReRelease`/`RERUN`), ou mention « reprise », « rétrospective », « version restaurée » dans le titre.
- **#evenement** : film de type `SPECIAL_EVENT`, tag `Showtime.Event.*`, ou mention dans le titre (ciné-débat, ciné-concert, rencontre avec, festival…). Le libellé est extrait.
- **Fin estimée** : début + durée (TMDB, sinon AlloCiné) + 15 min (`marge_fin_min`).
- **CinéPass** : `cinepass: true` sur toutes les séances des deux Pathé. **Badge indicatif** : AlloCiné ne signale ni les exclusions ni les suppléments. Le format (IMAX, 4DX, 3D…) est affiché à part.
- **id de séance** : `sha1(cinéma | film AlloCiné | début + version)` sur 12 caractères. La version entre dans le calcul pour distinguer deux séances VO et VF à la même heure.

### Correspondance TMDB

L'ordre de recherche est : titre original + année → titre français + année → titre seul. Le score combine 70 % de similarité de titre et 30 % de proximité d'année. Un film n'est accepté que si son score est ≥ 0,80 et dépasse le 2ᵉ candidat d'au moins 0,10.

En cas d'ambiguïté (homonymes la même année, par exemple), on départage par la durée : le candidat est retenu seulement s'il est le **seul** à avoir un titre quasi identique et une durée TMDB à ±5 min de la durée AlloCiné. La méthode est alors suffixée `+duree` dans le cache. Sinon le film va dans `non_identifies`, avec la raison et les candidats. Ces films restent visibles sur la page, mais sans lien Letterboxd et hors Raccourcis.

Pour corriger, ajoute une ligne dans `data/tmdb_overrides.json` :
```json
{ "Le Quai des brumes": 15727, "ac1000054151": 123456 }
```
La clé est le titre AlloCiné exact, ou `ac` + l'identifiant AlloCiné, visible dans `non_identifies`. Un film non identifié est retenté au bout de 7 jours.

## Dépannage

| Symptôme | Cause probable | Que faire |
|---|---|---|
| `statut_sources` en `echec_…` pour toutes les salles, erreurs 403/429 | AlloCiné bloque les IP de GitHub Actions | Lancer `fetch_showtimes.py` en local puis committer et pousser `data/` |
| Une salle en `echec_…` | panne passagère, ou code salle modifié | Attendre le run suivant ; si ça dure, lancer `scripts/decouvrir_salles.py` |
| Erreur « champ results absent (format modifié ?) » | l'API non officielle a changé | Ouvrir une issue / adapter `seances/allocine.py` |
| Film dans `non_identifies` | titre ambigu ou trop différent sur TMDB | Ajouter une correction dans `data/tmdb_overrides.json` |
| Pas d'affiche ni de synopsis | secret `TMDB_API_KEY` absent ou invalide | Vérifier le secret (log « TMDB_API_KEY absente ») |
| Plus aucune exécution planifiée | **désactivation automatique** (voir ci-dessous) | *Actions → Mise à jour des séances → Enable workflow* |
| Exécution en retard ou manquante | charge GitHub (documenté) | Rien à faire ; lancement manuel possible |

### Désactivation automatique des workflows planifiés

D'après la documentation GitHub, dans un dépôt public, *les workflows planifiés sont désactivés après 60 jours sans activité du dépôt*. GitHub ne précise pas ce qui compte comme « activité » : rien ne garantit que les commits automatiques du workflow suffisent. Pour éviter la coupure :

- fais au moins un commit manuel tous les deux mois (même minime, par exemple une correction dans `tmdb_overrides.json`) ;
- si GitHub l'a quand même désactivé, réactive-le depuis l'onglet *Actions* (bouton **Enable workflow**) : rien n'est perdu.

## Limites connues

- AlloCiné n'a **pas d'API officielle** : les endpoints peuvent changer sans préavis. Aucune source de repli n'a été validée.
- La plupart des salles publient leur programme semaine par semaine (le mercredi) : au-delà du mardi suivant, il y a peu de séances.
- La détection des événements dépend de ce qu'AlloCiné expose : les ciné-débats annoncés seulement sur le site de la salle ne sont pas détectés.
