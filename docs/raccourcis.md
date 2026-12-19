# Raccourcis iOS — liste Rappels « Grand Écran »

Deux raccourcis relient la page de séances à la liste Rappels **« Grand Écran »** (la liste, pas le cinéma `grand_ecran_chapelle`) :

1. **Import des séances spéciales** : automatisation quotidienne qui crée ou met à jour un rappel par film et par cinéma pour les avant-premières, reprises et événements.
2. **Mes films à l'affiche** : ouvre la page filtrée sur les films de ta liste, ou directement les séances d'un film.

Adresse de la page : `https://gmjbv.github.io/seances-nantes/` (dépôt `GMJBV/seances-nantes`). Si tu renommes le dépôt, remplace cette adresse partout dans ce guide.

---

## 0. Ce que les actions natives permettent (vérifié avant d'écrire ce guide)

Raccourcis n'a pas de documentation exhaustive en français. Voici ce qui a pu être vérifié, et avec quelle source.

| Besoin | Possible ? | Source |
|---|---|---|
| Ajouter des **tags** à un rappel | ✅ Oui, dans « Ajouter un nouveau rappel », « Rechercher des rappels » et « Modifier le rappel » | Apple, *Nouveautés de Raccourcis 15.4* : « Les tags de l'app Rappels sont désormais pris en charge dans les actions « Ajouter un nouveau rappel », « Rechercher des rappels » et « Modifier le rappel ». » |
| Modifier l'**échéance** et les **notes** d'un rappel existant | ✅ Oui, avec « Modifier le rappel » : un champ par action (Titre, Notes, Échéance, URL, Liste, Terminé…) | Référence tierce (matthewcassinelli.com, *Edit Reminder*) ; existence de l'action confirmée par Apple |
| **Rechercher un rappel par texte des notes** | 🟡 Probable (filtre « Notes » de « Rechercher des rappels »), **non confirmé par une source** | — : **alternative sans ce filtre décrite au §1.4** |
| Exécuter une automatisation **sans confirmation** | ✅ Oui (option qui remplace l'ancien réglage « Demander avant d'exécuter ») | Apple, *Nouveautés 15.4* et *Créer une automatisation personnelle* |

**Légende des noms d'actions** utilisés plus bas :
- ✅ libellé lu dans la documentation Apple en français ;
- ❓ libellé traduit de l'anglais, à confirmer sur ton iPhone. Si le nom diffère un peu, tape le début du nom dans la recherche d'actions.

> Je n'ai pas d'iPhone sous iOS 26 pour tester : chaque étape a un **test** qui dit ce que tu dois voir. Signale-moi tout écart, je corrigerai le guide.

---

## Préparation (une fois)

1. Vérifie que la liste **« Grand Écran »** existe dans Rappels.
2. Ouvre dans Safari `https://gmjbv.github.io/seances-nantes/data/nantes_seances_ios.json`. Tu dois voir un texte JSON qui commence par `{"version_schema": 1, "mis_a_jour": …`.
3. **Pour les premiers tests**, crée une liste **« Grand Écran TEST »** et utilise-la à la place de « Grand Écran » dans le raccourci 1. Tu remettras la vraie liste quand tout fonctionnera.

### Le fichier lu par les raccourcis

`data/nantes_seances_ios.json` pèse environ 45 Ko, contre environ 830 Ko pour le fichier de la page web.

```jsonc
{
  "mis_a_jour": "2026-12-19T08:07:12+01:00",
  "seances_speciales": [
    {
      "cle": "tmdb47620-cinematographe",            // identifiant du rappel, écrit dans ses notes
      "titre": "Poison",
      "cinema_nom": "Le Cinématographe",
      "letterboxd": "https://letterboxd.com/tmdb/47620/",
      "tags_noms": ["rediff"],                       // preview | rediff | evenement (sans #)
      "evenement": null,
      "prochaine": { "debut": "2026-12-19T14:00:00+01:00", "fin_texte": "15:40", … },
      "autres_seances": ["dim. 20/12 20:45 (VO)", …],
      "notes": "Le Cinématographe — Fin estimée : 15:40\nSéance : sam. 19/12 14:00 (VO)\nAutres séances : …\nClé : tmdb47620-cinematographe"
    }
  ],
  "a_l_affiche": [{ "tmdb_id": 289, "titre": "Casablanca" }, …],
  "ids_a_l_affiche": ",22968,1300926,289,…,"
}
```

Le champ `notes` est **déjà mis en forme** par le serveur. Le raccourci n'a ni date à formater ni texte à assembler, ce qui le rend nettement plus fiable. La ligne `Séance : …` change dès que la prochaine séance change : c'est elle qui déclenche une mise à jour.

---

## 1. Raccourci « Import séances spéciales »

Crée un nouveau raccourci nommé **Import séances spéciales**.

### 1.1 Lire le fichier

| # | Action | Réglages | Résultat / variable |
|---|---|---|---|
| 1 | **URL** ❓ | `https://gmjbv.github.io/seances-nantes/data/nantes_seances_ios.json` | |
| 2 | **Obtenir le contenu de l'URL** ✅ | Méthode GET (par défaut) | Dictionnaire |
| 3 | **Obtenir la valeur du dictionnaire** ✅ | Obtenir **Valeur** pour la clé `seances_speciales` dans *Contenu de l'URL* | |
| 4 | **Définir la variable** ❓ | Nom : `Speciales` | `Speciales` = liste des entrées |
| 5 | **Définir la variable** ❓ | Entrée : nombre `0` ; nom : `NbCrees` | |
| 6 | **Définir la variable** ❓ | Entrée : nombre `0` ; nom : `NbMaj` | |

> **Test 1** : ajoute temporairement **Coup d'œil** ❓ après l'action 4, puis lance le raccourci. Tu dois voir une liste d'éléments, environ 40 un jour normal. Au premier lancement, iOS demande l'autorisation de se connecter à `github.io` : touche **Toujours autoriser**. Supprime ensuite le Coup d'œil.

### 1.2 Boucle sur chaque séance spéciale

| # | Action | Réglages | Variable |
|---|---|---|---|
| 7 | **Répéter avec chaque élément** ❓ | dans `Speciales` | *Élément répété* (un dictionnaire) |
| 8 | **Obtenir la valeur du dictionnaire** ✅ | clé `cle` dans *Élément répété* | → **Définir la variable** `Cle` |
| 9 | **Obtenir la valeur du dictionnaire** ✅ | clé `notes` dans *Élément répété* | → **Définir la variable** `NotesJSON` |
| 10 | **Obtenir la valeur du dictionnaire** ✅ | clé `prochaine.debut` dans *Élément répété* (la notation pointée lit une clé imbriquée) | → **Définir la variable** `Debut` |

Si `prochaine.debut` ne fonctionne pas, fais deux actions à la suite : clé `prochaine`, puis clé `debut`.

### 1.3 Chercher le rappel existant (méthode principale)

| # | Action | Réglages |
|---|---|---|
| 11 | **Rechercher des rappels** ✅ | **Ajouter un filtre** : *Liste* **est** `Grand Écran` ; *Notes* **contient** `Cle` (variable) ; *Est terminé* **est faux**. Limite : 1 |
| 12 | **Définir la variable** | `Existant` |
| 13 | **Si** ❓ | `Existant` **n'a aucune valeur** |

**Seuls les rappels dont les notes contiennent la clé** (`tmdb…-cinéma`) sont trouvés. Tes rappels « classiques », sans clé, ne peuvent donc jamais être touchés.

> **Test 2** : si le filtre **Notes** n'existe pas dans « Rechercher des rappels », utilise l'alternative du §1.4.

### 1.4 Alternative si le filtre « Notes » n'existe pas

Remplace les actions 11 et 12 par une recherche unique **avant** la boucle (juste après l'action 6), puis par une boucle interne.

**Avant la boucle :**

| # | Action | Réglages |
|---|---|---|
| 6 b | **Rechercher des rappels** ✅ | *Liste* **est** `Grand Écran` ; *Est terminé* **est faux** |
| 6 c | **Définir la variable** | `Ma liste` |

**Dans la boucle, à la place des actions 11 et 12 :**

| # | Action | Réglages |
|---|---|---|
| 11′ | **Définir la variable** | `Existant` = *(rien : laisse l'entrée vide)* |
| 11″ | **Répéter avec chaque élément** | dans `Ma liste` (Raccourcis l'appelle *Élément répété 2*) |
| | ↳ **Si** | *Élément répété 2* › **Notes** **contient** `Cle` → **Définir la variable** `Existant` = *Élément répété 2* |
| | ↳ **Fin si / Fin de la répétition** | |

Cette version est plus lente : elle compare chaque séance à chaque rappel. Elle reste correcte, et ne touche toujours que les rappels qui contiennent la clé.

### 1.5 Créer le rappel s'il n'existe pas

Dans la branche **Si** (`Existant` n'a aucune valeur) :

| # | Action | Réglages |
|---|---|---|
| 14 | **Obtenir la valeur du dictionnaire** | clé `titre` dans *Élément répété* → `Titre` |
| 15 | **Obtenir la valeur du dictionnaire** | clé `letterboxd` dans *Élément répété* → `Lien` |
| 16 | **Obtenir la valeur du dictionnaire** | clé `tags_noms` dans *Élément répété* → `Tags` |
| 17 | **Ajouter un nouveau rappel** ✅ | Titre : `Titre` · Liste : **Grand Écran** · **Alerte / Me rappeler : à une date** = `Debut` · URL : `Lien` · Notes : `NotesJSON` · **Tags** : `Tags` |
| 18 | **Calculer** ❓ | `NbCrees` + 1 → **Définir la variable** `NbCrees` |

> **Test 3** : après un lancement, ouvre la liste. Pour chaque séance spéciale, tu dois voir un rappel au titre du film, avec :
> - une date et une heure égales à la prochaine séance ;
> - le lien Letterboxd ;
> - les tags `#rediff`, `#preview` ou `#evenement` ;
> - des notes qui commencent par « Le Cinématographe — Fin estimée : 15:40 » et finissent par « Clé : tmdb47620-cinematographe ».
>
> **Point à vérifier** : la date `2026-12-19T14:00:00+01:00` (texte ISO 8601) doit être reconnue comme une date. Si l'échéance reste vide, ajoute **Obtenir les dates de l'entrée** ❓ sur `Debut`, juste après l'action 10.
>
> **Si le paramètre Tags refuse une liste**, essaie le texte `Tags` tel quel. En dernier recours, utilise l'action **Ajouter ou supprimer des tags** 🟡 (« Add or Remove Tags », présente dans les actions de Rappels) après la création.

### 1.6 Mettre à jour si la prochaine séance a changé

Dans la branche **Sinon** :

| # | Action | Réglages |
|---|---|---|
| 19 | **Obtenir les détails des rappels** ❓ | **Notes** de `Existant` → `NotesActuelles` |
| 20 | **Si** | `NotesActuelles` **n'est pas** `NotesJSON` |
| 21 | ↳ **Modifier le rappel** 🟡 | **Définir** *Échéance* de `Existant` sur `Debut` |
| 22 | ↳ **Modifier le rappel** 🟡 | **Définir** *Notes* de `Existant` sur `NotesJSON` |
| 23 | ↳ **Calculer** | `NbMaj` + 1 → **Définir la variable** `NbMaj` |
| 24 | **Fin si** (action 20) · **Fin si** (action 13) · **Fin de la répétition** (action 7) | |

« Modifier le rappel » ne change **qu'un champ par action** : d'où les deux actions 21 et 22. Les rappels terminés sont exclus par le filtre « Est terminé est faux ». Si tu coches un rappel, il n'est plus jamais modifié. En revanche, si une nouvelle séance spéciale apparaît plus tard, un nouveau rappel sera créé.

> **Test 4** : dans un rappel créé par le raccourci, modifie à la main une lettre de la ligne « Séance : … », puis relance le raccourci. Les notes doivent revenir au texte d'origine, et l'échéance doit être celle de la prochaine séance. Un rappel sans « Clé : » ne doit jamais changer.

### 1.7 Fin

| # | Action | Réglages |
|---|---|---|
| 25 | **Afficher la notification** ✅ | `Séances spéciales : NbCrees créé(s), NbMaj mis à jour` |

C'est facultatif : supprime cette action si tu ne veux aucune notification.

### 1.8 Automatisation quotidienne sans confirmation

1. App **Raccourcis** → onglet **Automatisation** → **Créer une automatisation personnelle** ✅ (ou **+**).
2. Déclencheur : **Heure de la journée** ✅ → **9:00**, **Tous les jours**.
3. Choisis **Exécuter immédiatement** ❓. Sur les anciennes versions, le réglage s'appelait « Demander avant d'exécuter », à désactiver. Désactive aussi **M'avertir lors de l'exécution** ❓ si tu ne veux pas de bannière.
4. Action : **Exécuter le raccourci** → *Import séances spéciales*.
5. Facultatif : une seconde automatisation à **14:00**, après la collecte de 13 h.

9 h et 14 h laissent une marge après les collectes de 8 h et 13 h, que GitHub lance parfois avec du retard.

> **Test 5** : le lendemain, vers 9 h, la notification du §1.7 apparaît, sans demande de confirmation. Dans *Raccourcis → Automatisation*, l'automatisation est marquée comme exécutée.

---

## 2. Raccourci « Mes films à l'affiche »

Crée un raccourci nommé **Mes films à l'affiche**.

### 2.1 Collecter les ID TMDB de la liste

| # | Action | Réglages | Variable |
|---|---|---|---|
| 1 | **Rechercher des rappels** ✅ | *Liste* **est** `Grand Écran` ; *Est terminé* **est faux** | |
| 2 | **Répéter avec chaque élément** | dans *Rappels* | |
| 3 | ↳ **Obtenir les détails des rappels** ❓ | **URL** de *Élément répété* | |
| 4 | ↳ **Faire correspondre le texte** ❓ | Motif : `/tmdb/(\d+)` dans *URL* | |
| 5 | ↳ **Obtenir le groupe à l'index** ❓ | groupe **1** dans *Correspondances* | |
| 6 | ↳ **Si** | *Groupe* **a une valeur** | |
| 7 | ↳↳ **Ajouter à la variable** ❓ | `IDs` ← *Groupe* | `IDs` |
| 8 | ↳↳ **Ajouter à la variable** | `Films` ← texte `Élément répété (titre) · Groupe` (ex. « Casablanca · 289 ») | `Films` |
| 9 | ↳ **Fin si** · **Fin de la répétition** | | |

Les rappels sans URL Letterboxd au format `/tmdb/ID` sont simplement ignorés.

### 2.2 Ouvrir la page filtrée

| # | Action | Réglages |
|---|---|---|
| 10 | **Combiner le texte** ❓ | `IDs` avec **séparateur personnalisé** `,` → `ListeIDs` |
| 11 | **URL** | `https://gmjbv.github.io/seances-nantes/?watchlist=ListeIDs` |
| 12 | **Ouvrir les URL** ❓ | |

> **Test 6** : la page s'ouvre avec le filtre **⭐ Mes films à l'affiche** actif et seulement tes films. Le paramètre `?watchlist=…` disparaît aussitôt de la barre d'adresse : la page l'a enregistré localement et nettoyé l'URL.
>
> Si un film de ta liste n'est pas à l'affiche, il n'apparaît pas. Si aucun ne l'est, la page affiche « Aucun film de ta liste n'a de séance pour cette sélection. »

### 2.3 Option : choisir un film et ouvrir directement ses séances

À insérer **à la place** des actions 10 à 12 si tu préfères un menu. Tu peux aussi en faire un 3ᵉ raccourci.

| # | Action | Réglages |
|---|---|---|
| A | **Obtenir le contenu de l'URL** ✅ | `https://gmjbv.github.io/seances-nantes/data/nantes_seances_ios.json` |
| B | **Obtenir la valeur du dictionnaire** ✅ | clé `ids_a_l_affiche` → `AlAffiche` (texte du type `,289,1170608,`) |
| C | **Répéter avec chaque élément** | dans `Films` |
| D | ↳ **Faire correspondre le texte** | Motif `(\d+)$` dans *Élément répété* → **Obtenir le groupe à l'index** 1 → `Id` |
| E | ↳ **Si** | `AlAffiche` **contient** `,Id,` (virgules comprises, pour ne pas confondre 28 et 289) |
| F | ↳↳ **Ajouter à la variable** | `Choix` ← *Élément répété* |
| G | ↳ **Fin si** · **Fin de la répétition** | |
| H | **Choisir dans la liste** ❓ | dans `Choix`, invite « Quel film ? » |
| I | **Faire correspondre le texte** | `(\d+)$` dans *Élément choisi* → **Obtenir le groupe à l'index** 1 → `IdChoisi` |
| J | **Ouvrir les URL** | `https://gmjbv.github.io/seances-nantes/?film=IdChoisi` |

> **Test 7** : le menu ne propose que les films de ta liste qui ont au moins une séance à venir (« Casablanca · 289 »…). Choisis-en un : la page affiche « Toutes les séances à venir de « Casablanca » », groupées par cinéma et par jour.

---

## 3. Dépannage

| Symptôme | Piste |
|---|---|
| « Obtenir le contenu de l'URL » échoue | Vérifie l'URL dans Safari ; Pages met parfois une minute à publier après la collecte. |
| Rien n'est créé, aucune erreur | Ajoute **Coup d'œil** sur `Speciales` : si la liste est vide, il n'y a simplement aucune séance spéciale à venir. |
| Doublons de rappels | Le filtre ou la comparaison sur `Cle` ne marche pas : vérifie que les notes contiennent bien « Clé : tmdb…-… », puis passe à l'alternative du §1.4. |
| Échéance vide | Voir le point à vérifier du test 3 (« Obtenir les dates de l'entrée »). |
| L'automatisation demande une confirmation | Rouvre l'automatisation et choisis **Exécuter immédiatement**. |
| La page affiche encore des films retirés de ma liste | La watchlist de l'URL est **fusionnée** avec celle du navigateur : retire le film avec ★ sur la page. |

## 4. Confidentialité

- La watchlist ne quitte jamais le téléphone. Seuls des ID TMDB passent dans l'URL, et ils sont aussitôt retirés de la barre d'adresse et gardés dans le navigateur.
- Les raccourcis ne font qu'**un seul type d'appel réseau** : la lecture d'un fichier public de ton propre site GitHub Pages.
