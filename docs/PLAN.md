# Plan — Séances Nantes × liste « Grand Écran »

Étape 1 : plan, schéma JSON et découverte des salles. Ce plan attend ta validation.

## 1. Source des séances : ce qui a été vérifié (19/12/2026)

Les deux endpoints JSON non officiels ci-dessous ont été appelés pour de vrai.

| Endpoint | Rôle |
|---|---|
| `GET https://www.allocine.fr/_/autocomplete/{requête}` | recherche de salles (`entity_type: "theater"`, `entity_id` = code) |
| `GET https://www.allocine.fr/_/showtimes/theater-{code}/d-{AAAA-MM-JJ}/p-{page}/` | séances d'une salle pour un jour, 15 films par page |

### Codes validés (`scripts/decouvrir_salles.py`, résultat dans `data/salles_decouvertes.json`)

| Clé interne | Code | Libellé AlloCiné | Séances le 19/12 |
|---|---|---|---|
| `pathe_nantes` | P0196 | Pathé Nantes Centre ville | 54 |
| `pathe_atlantis` | P0667 | Pathé Atlantis Nantes - Saint-Herblain - IMAX | 64 (2 pages) |
| `katorza` | P0052 | Katorza | 24 |
| `cineville_saint_sebastien` | P4024 | Cinéville Saint-Sébastien-sur-Loire | 36 |
| `cine_pole_sud` | P5385 | Ciné Pôle Sud | 51 |
| `grand_ecran_chapelle` | W4424 | « La Chapelle-sur-Erdre » | 28 |
| `cinematographe` | P1199 | Le Cinematographe | 11 |

Pour `W4424`, AlloCiné affiche le nom de la commune, pas « Grand Écran ». La page de la salle indique le circuit `"Cinémas Grand Ecran"`, au 20 avenue des Perrières. À confirmer par toi.

### Champs observés, utiles pour les règles métier

- **Version** : `showtimes` contient les groupes `original`, `original_st`, `multiple`, `multiple_st`, `multiple_sme`, etc. Chaque séance a un champ `diffusionVersion` :
  - `ORIGINAL` → VO (VOSTFR ou VO pure) ;
  - `LOCAL` → film francophone en français : **compté comme VO** ;
  - `DUBBED` → VF doublée.
  Cette règle est simple et fiable, donc pas besoin de deviner la langue.
- **Avant-première** : `showtime.isPreview`, `movie.flags.hasPreview`, `movie.customFlags.isPremiere`.
- **Ressortie** : une entrée `movie.releases[]` avec `name: "ReRelease"` et `tagFlags: ["RERUN"]`, ou le tag `AFCAE : Label Patrimoine et Répertoire`. On y ajoute la règle des 12 mois (date de sortie FR TMDB, ou à défaut celle d'AlloCiné).
- **Événements** : ⚠ aucun champ dédié dans l'échantillon du jour. Je dois balayer les 14 jours des 7 salles à l'étape 2 avant de figer la règle. En attendant, piste par mots-clés (ciné-débat, ciné-concert, rencontre, festival…) dans le titre et les tags.
- **Durée** : chaîne `"2h 40min"` à analyser ; complétée par TMDB.
- **Heure** : `startsAt` sans fuseau (`2026-12-19T13:45:00`) → interprétée en Europe/Paris.
- **CinéPass** : ⚠ aucun champ ne signale une exclusion ou un supplément. On a seulement les tags de format (`Auditorium.Experience.*`, `Format.Projection.3d`, IMAX dans le nom de salle…). Le badge reste **indicatif**, avec le format affiché à côté.
- **Jour sans séance** : `error: true`, `message: "no.showtime.error"`, plus un champ `nextDate`. C'est un résultat vide, pas une panne.
- **Profondeur réelle** : la plupart des salles ne publient que la semaine en cours (jusqu'au mardi). Sur 14 jours, beaucoup de jours seront vides. On utilisera `nextDate` pour sauter les jours vides et économiser des requêtes.

### Risques et repli

- **API non documentée** : elle peut changer de format ou de chemin sans préavis. Parade : validation du schéma à la lecture, erreurs explicites dans `statut_sources`, et conservation des dernières données connues.
- **Blocage des IP GitHub Actions** (Cloudflare ou autre) : non testable depuis ici. Je le vérifierai au premier lancement. Si c'est bloqué, la parade est de lancer `fetch_showtimes.py` en local et de pousser.
- **Source de repli** : je n'en ai **vérifié aucune**. Les sites des salles (Pathé, Katorza, Cinématographe…) ont chacun leur format, non examiné. Je ne propose pas de repli tant que je ne l'ai pas testé.
- Une incohérence ponctuelle a été vue au 1ᵉʳ lancement (Pathé Atlantis en échec, OK au 2ᵉ). Cela confirme le besoin de retries.

## 2. Arborescence

```
.
├── config.toml                  # cinémas + codes, marge (15 min), horizon (14 j), tranches, délais réseau
├── fetch_showtimes.py           # point d'entrée : collecte → TMDB → data/nantes_seances.json (--dry-run)
├── seances/                     # paquet Python
│   ├── allocine.py              #   client HTTP (retries, backoff, pause 1–2 s, UA, timeout) + parsing
│   ├── tmdb.py                  #   recherche + score de confiance, cache, overrides
│   ├── regles.py                #   VO/VF, séances spéciales, fin estimée, tranches, id stable
│   └── sortie.py                #   assemblage du JSON final + section seances_speciales
├── scripts/decouvrir_salles.py  # ✔ fait
├── data/
│   ├── nantes_seances.json      # publié
│   ├── tmdb_cache.json          # commité (pas de données perso)
│   ├── tmdb_overrides.json      # corrections manuelles
│   └── salles_decouvertes.json
├── tests/ (pytest + fixtures AlloCiné réelles anonymisées → aussi utilisées par --dry-run)
├── site/ index.html, style.css, app.js
├── docs/ PLAN.md, raccourcis.md
├── .github/workflows/update.yml
├── requirements.txt (tzdata, requests) · requirements-dev.txt (pytest)
├── .env.example (TMDB_API_KEY=) · .gitignore (.env, .venv…)
└── README.md
```

Déploiement Pages par l'action officielle (`actions/upload-pages-artifact` + `actions/deploy-pages`). On publie `site/` et `data/nantes_seances.json`, sans branche `gh-pages`. Le JSON est servi à la même origine que la page, ce qui évite les soucis CORS.

## 3. Schéma de `data/nantes_seances.json`

```jsonc
{
  "version_schema": 1,
  "mis_a_jour": "2026-12-19T08:04:12+01:00",
  "horizon": { "debut": "2026-12-19", "fin": "2027-01-01" },
  "statut_sources": {
    "katorza": {
      "statut": "ok",                       // ok | partiel | echec_donnees_conservees | echec_sans_donnees
      "derniere_reussite": "2026-12-19T08:03:40+01:00",
      "nb_seances": 24,
      "erreur": null
    }
  },
  "cinemas": {
    "katorza": { "nom": "Katorza", "ville": "Nantes", "code_allocine": "P0052", "cinepass": false }
  },
  "films": [
    {
      "cle": "tmdb1234567",                  // ou "ac1000024810" si non identifié TMDB
      "tmdb_id": 1234567,                    // null si non identifié
      "allocine_id": 1000024810,
      "titre": "La Bola Negra",
      "titre_original": "La Bola Negra",
      "annee": 2026,
      "duree_min": 160,
      "date_sortie_fr": "2026-12-16",
      "affiche": "https://image.tmdb.org/t/p/w342/xxx.jpg",
      "synopsis": "…",
      "letterboxd": "https://letterboxd.com/tmdb/1234567/",
      "a_seance_vo": true,
      "seances": {
        "katorza": [
          {
            "id": "a1b2c3d4e5f6",                 // sha1(cinema|film|debut)[:12]
            "debut": "2026-12-19T13:45:00+01:00",
            "fin_estimee": "2026-12-19T16:40:00+01:00",
            "version": "VO",                      // VO | VF
            "version_detail": "VOSTFR",           // VOSTFR | VO | VF | VF_SME…
            "tranche": "apres_midi",              // matin | apres_midi | soiree | nuit
            "tags": ["rediff"],                   // preview | rediff | evenement
            "evenement": null,                    // libellé si #evenement
            "formats": ["Numérique"],
            "cinepass": false,
            "reservation": "https://…"
          }
        ]
      }
    }
  ],
  "non_identifies": [
    { "allocine_id": 1000099999, "titre": "…", "titre_original": "…", "annee": 2026,
      "raison": "ambigu: 2 candidats score 0.71/0.69", "candidats": [123, 456] }
  ],
  "seances_speciales": [
    {
      "cle": "tmdb1234567-katorza",
      "tmdb_id": 1234567,
      "titre": "La Bola Negra",
      "cinema": "katorza",
      "cinema_nom": "Katorza",
      "letterboxd": "https://letterboxd.com/tmdb/1234567/",
      "tags": ["#rediff"],
      "evenement": null,
      "prochaine": { "debut": "2026-12-19T13:45:00+01:00", "fin_estimee": "2026-12-19T16:40:00+01:00",
                     "debut_texte": "sam. 19/12 13:45", "fin_texte": "16:40" },
      "autres_seances": ["dim. 20/12 18:00", "mar. 22/12 20:30"],
      "notes": "Katorza — Fin estimée : 16:40\n…\nAutres séances : …\nclé : tmdb1234567-katorza"
    }
  ]
}
```

Notes sur le schéma :

- Les films non identifiés par TMDB apparaissent quand même sur la page, avec la clé `ac…` et sans lien Letterboxd. Ils n'entrent pas dans `seances_speciales`, car la clé iOS exige un ID TMDB.
- Dans `seances_speciales`, les champs `*_texte` et `notes` sont pré-formatés. Raccourcis manipule mal les dates et les textes : ce pré-formatage lui évite de le faire.
- Le front filtre la VO par défaut, avec `a_seance_vo` pour masquer un film sans séance VO.

## 4. TMDB

`search/movie` avec `language=fr-FR`, essayé dans cet ordre :

1. titre original + `primary_release_year` ;
2. titre FR + année ;
3. titre seul.

Le score de confiance combine :

- la similarité du titre (normalisé, sans accents) ;
- l'écart d'année (0 ou ±1) ;
- la durée, si elle est connue.

On accepte au-dessus d'un seuil, avec un écart minimal sur le 2ᵉ candidat. Sinon, le film va dans `non_identifies`. `tmdb_overrides.json` a toujours priorité. Un film présent dans le cache n'est jamais réinterrogé. La clé est lue dans l'environnement (`TMDB_API_KEY`) ou dans `.env` : jamais écrite dans le JSON ni dans les logs.

## 5. GitHub Actions — horaires et heure d'été

Le cron est en UTC. On déclare les deux variantes de chaque horaire :

- `0 6 * * *` et `0 7 * * *` → 8 h ;
- `0 11 * * *` et `0 12 * * *` → 13 h ;
- `0 8 * * 3` et `0 9 * * 3` → 10 h le mercredi.

Une première étape compare `github.event.schedule` (le cron qui a déclenché le run) au décalage réel de Paris : +2 en été, +1 en hiver. Elle arrête le run « jumeau » s'il ne correspond pas à la saison en cours. On compare avec le cron déclencheur, pas avec l'heure courante, pour être robuste aux retards fréquents des crons GitHub (souvent 5 à 30 min). `workflow_dispatch` saute ce contrôle. `concurrency: group: update, cancel-in-progress: false`.

À propos de la désactivation automatique : GitHub désactive les workflows planifiés d'un dépôt public après **60 jours sans activité**. Je vérifierai dans la doc, à l'étape 2, si les commits du bot (`GITHUB_TOKEN`) comptent comme activité. Sinon, la parade sera documentée : un commit manuel, ou un bouton « Enable workflow ».

## 6. Interface et Raccourcis

Ils suivent le cahier des charges (étapes 3 et 4). Pour les Raccourcis, la vérification des actions natives (tags, recherche dans les notes, modification de l'échéance) est faite à l'étape 4, avant toute description.

## 7. Questions et points à valider

1. `W4424` est-il bien ton « Grand Écran » de La Chapelle-sur-Erdre ?
2. Je propose `config.toml` (lu par `tomllib`, inclus dans Python) plutôt que YAML : une dépendance de moins. OK ?
3. Horizon de 14 jours : on garde, même si les salles publient surtout la semaine en cours ? Avec `nextDate`, le coût reste faible.
4. Les films non identifiés par TMDB sont affichés sur la page mais exclus du flux iOS. OK ?
5. `git` n'est pas installé sur cette machine. Il faudra l'installer, ou bien faire la création du dépôt et le push toi-même. Rien ne sera poussé sans ton accord.
