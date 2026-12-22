# Raccourcis pour un iPhone en anglais

Deux raccourcis relient la page de séances à ta liste Rappels **« Grand Écran »** :

1. **Import séances** : chaque jour, il crée ou met à jour un rappel par film et par cinéma pour les avant-premières, reprises et événements.
2. **Mes films** : il ouvre la page filtrée sur les films de ta liste, ou les séances d'un seul film.

Les explications sont en français, et tout ce que tu dois toucher sur l'écran est écrit **en anglais**, comme sur ton iPhone. Adresse de la page : `https://gmjbv.github.io/seances-nantes/`.

**Ce qui n'a pas été testé.** Ce guide a été écrit sans iPhone. Les noms d'actions viennent de la documentation Apple en anglais et du catalogue de Matthew Cassinelli (sources à la fin). Les points incertains sont signalés par ⚠️, avec une solution de repli. Fais les tests au fur et à mesure.

---

## Avant de commencer

### Quatre gestes à connaître

- **Ajouter une action :** dans le raccourci, touche la barre de recherche des actions en bas, tape le nom anglais, touche le résultat.
- **Donner un nom à un résultat :** ajoute l'action **Set Variable** juste après, et tape le nom. Dans ce guide, « → `Cle` » veut dire : ajoute **Set Variable**, nom `Cle`.
- **Utiliser une variable :** touche le champ à remplir, puis choisis la variable dans la barre au-dessus du clavier (ou **Select Variable**).
- **Placer une action dans une boucle ou une condition :** fais-la glisser entre **Repeat with Each** et **End Repeat**, ou entre **If** et **End If**.

### Préparation

1. Dans **Reminders**, vérifie que la liste **Grand Écran** existe. Garde son nom français : il n'est pas traduit par l'iPhone.
2. Crée une liste **Grand Écran TEST**. Utilise-la à la place de **Grand Écran** dans le raccourci 1 tant que tout n'est pas validé.
3. Ouvre dans Safari `https://gmjbv.github.io/seances-nantes/data/nantes_seances_ios.json`. Tu dois voir un texte qui commence par `{` et contient `"version_schema"`.

---

## 1. Raccourci « Import séances »

Dans **Shortcuts**, touche **+** et nomme le raccourci **Import séances**.

### 1.1 Lire le fichier

| # | Action | Réglages |
|---|---|---|
| 1 | **URL** | `https://gmjbv.github.io/seances-nantes/data/nantes_seances_ios.json` |
| 2 | **Get Contents of URL** | l'URL ci-dessus, **Method** : GET |
| 3 | **Get Dictionary Value** | Get **Value** for `seances_speciales` in *Contents of URL* → `Speciales` |
| 4 | **Number** | `0` → `NbCrees` |
| 5 | **Number** | `0` → `NbMaj` |

> **Test 1.** Ajoute **Quick Look** à la fin, avec `Speciales` en entrée, puis lance le raccourci avec ▶. Si l'iPhone demande l'accès à `gmjbv.github.io`, accepte de façon permanente (**Always Allow**). Tu dois voir plusieurs éléments, souvent une quarantaine. Supprime ensuite **Quick Look**.

### 1.2 Parcourir les séances spéciales

| # | Action | Réglages |
|---|---|---|
| 6 | **Repeat with Each** | item in `Speciales` |

Place les actions suivantes, jusqu'au §1.5 inclus, **dans cette boucle**. *Repeat Item* désigne la séance en cours.

| # | Action | Réglages |
|---|---|---|
| 7 | **Get Dictionary Value** | Get **Value** for `cle` in *Repeat Item* → `Cle` |
| 8 | **Get Dictionary Value** | Get **Value** for `notes` in *Repeat Item* → `NotesJSON` |
| 9 | **Get Dictionary Value** | Get **Value** for `prochaine` in *Repeat Item* |
| 10 | **Get Dictionary Value** | Get **Value** for `debut` in *Dictionary Value* (le résultat de l'action 9) |
| 11 | **Get Dates from Input** | le résultat de l'action 10 → `Debut` |

L'action 11 transforme le texte `2026-12-19T14:00:00+01:00` en vraie date.

### 1.3 Chercher le rappel existant

| # | Action | Réglages |
|---|---|---|
| 12 | **Find Reminders** | trois fois **Add Filter** : **List** *is* `Grand Écran` ; **Is Completed** *is* No (ou **Is Not Completed**) ; **Notes** *contains* `Cle`. Règle sur **All** are true, active **Limit** et mets 1. → `Existant` |

Seuls les rappels dont les notes contiennent la clé (`tmdb…-cinema`) sont trouvés. **Tes rappels habituels, sans clé, ne sont jamais modifiés.**

⚠️ **Si « Notes » n'est pas proposé dans les filtres**, remplace l'action 12 par ceci :

1. **Avant la boucle**, juste après l'action 5 : **Find Reminders**, avec seulement les filtres **List** *is* `Grand Écran` et **Is Completed** *is* No, sans limite → `MaListe`.
2. **À la place de l'action 12**, dans la boucle :

| Action | Réglages |
|---|---|
| **Nothing** | puis → `Existant` (vide la variable avant chaque recherche) |
| **Repeat with Each** | item in `MaListe` |
| ↳ **Get Details of Reminders** | Get **Notes** from *Repeat Item 2* |
| ↳ **If** | *Notes* **contains** `Cle` |
| ↳↳ **Set Variable** | `Existant` = *Repeat Item 2* |
| ↳ **End If**, puis **End Repeat** | supprime **Otherwise** si l'iPhone l'a ajouté |

C'est plus lent, mais le résultat est le même.

### 1.4 Créer le rappel s'il n'existe pas

| # | Action | Réglages |
|---|---|---|
| 13 | **If** | `Existant` **does not have any value** |
| 14 | ↳ **Get Dictionary Value** | Get **Value** for `titre` in *Repeat Item* → `Titre` |
| 15 | ↳ **Get Dictionary Value** | Get **Value** for `letterboxd` in *Repeat Item* → `Lien` |
| 16 | ↳ **Get Dictionary Value** | Get **Value** for `tags_noms` in *Repeat Item* → `MesTags` |
| 17 | ↳ **Add New Reminder** | Add `Titre` to **Grand Écran** with **Alert**, à l'heure `Debut`. Déplie l'action (flèche ou **Show More**) : **URL** = `Lien`, **Notes** = `NotesJSON`, **Tags** = `MesTags` |
| 18 | ↳ **Calculate** | `NbCrees` **+** `1` → `NbCrees` |

⚠️ **Si Tags refuse la variable**, laisse ce champ vide : tout le reste fonctionne sans tags.

> **Test 2.** Lance le raccourci, puis ouvre la liste dans **Reminders**. Chaque séance spéciale doit avoir un rappel avec :
> - la date et l'heure de la prochaine séance ;
> - le lien Letterboxd ;
> - le tag `#rediff`, `#preview` ou `#evenement` ;
> - des notes qui finissent par « Clé : tmdb11299-cinematographe » (le numéro et le cinéma varient).
>
> Relance-le aussitôt : **aucun doublon** ne doit apparaître. S'il y en a, passe à la méthode de repli du §1.3.

### 1.5 Mettre à jour si la séance a changé

Dans la partie **Otherwise** du **If** de l'action 13 :

| # | Action | Réglages |
|---|---|---|
| 19 | **Get Details of Reminders** | Get **Notes** from `Existant` → `NotesActuelles` |
| 20 | **If** | `NotesActuelles` **is not** `NotesJSON` |
| 21 | ↳ **Edit Reminder** | **Set** **Due Date** of `Existant` to `Debut` |
| 22 | ↳ **Edit Reminder** | **Set** **Notes** of `Existant` to `NotesJSON` |
| 23 | ↳ **Calculate** | `NbMaj` **+** `1` → `NbMaj` |

**Edit Reminder** ne change qu'un champ à la fois, d'où les deux actions. Il reste ensuite, dans l'ordre : **End If** (action 20), **End If** (action 13), **End Repeat** (action 6).

> **Test 3.** Dans un rappel créé par le raccourci, change une lettre de la ligne « Séance : … », puis relance. Les notes doivent redevenir correctes. Un rappel sans « Clé : » ne doit pas bouger.

Si tu coches un rappel, il n'est plus modifié. Mais si le film a encore des séances spéciales, le prochain lancement crée un nouveau rappel. Pour ne plus le voir, attends la fin des séances avant de cocher.

### 1.6 Notification (facultatif)

Après **End Repeat** :

| # | Action | Réglages |
|---|---|---|
| 24 | **Show Notification** | `Séances : ` `NbCrees` ` créées, ` `NbMaj` ` mises à jour` |

Quand les tests 1 à 3 sont bons, remplace **Grand Écran TEST** par **Grand Écran** dans les actions **Find Reminders** et **Add New Reminder**.

### 1.7 Lancer le raccourci chaque jour

La marche à suivre dépend de ta version : **Settings › General › About › iOS Version**.

**iOS 27**

1. Dans **Shortcuts**, ouvre **Import séances** et touche **Edit**, puis **Automation**.
2. Choisis **Time of Day** : **9:00 AM**, tous les jours (**Daily**).
3. Pour qu'il tourne sans rien demander : **Edit**, ouvre les réglages du raccourci, touche **Privacy**, puis active **Allow Running When Locked**.

**iOS 26 ou plus ancien**

1. Dans **Shortcuts**, touche l'onglet **Automation**, puis **+** (ou **Create Personal Automation**).
2. Choisis **Time of Day** : **9:00 AM**, **Daily**.
3. Choisis **Run Immediately** ⚠️. Si tu vois plutôt **Ask Before Running**, désactive-le et confirme avec **Don't Ask**.
4. Touche **Next**, puis choisis le raccourci **Import séances**.

Facultatif : ajoute un second horaire à **2:00 PM**, après la collecte de 13 h. Ces horaires laissent une marge, car GitHub lance parfois les collectes en retard.

> **Test 4.** Règle d'abord l'heure à deux minutes plus tard et verrouille l'iPhone. La notification doit arriver sans question. Remets ensuite **9:00 AM**. Si rien ne se passe téléphone verrouillé, réessaie déverrouillé : l'accès aux rappels peut demander un premier accord.

---

## 2. Raccourci « Mes films »

Crée un second raccourci nommé **Mes films**.

### 2.1 Relever les films de la liste

| # | Action | Réglages |
|---|---|---|
| 1 | **Find Reminders** | **Add Filter** : **List** *is* `Grand Écran` ; **Is Completed** *is* No |
| 2 | **Repeat with Each** | item in *Reminders* |
| 3 | ↳ **Get Details of Reminders** | Get **URL** from *Repeat Item* |
| 4 | ↳ **Match Text** | Match `/tmdb/(\d+)` in *URL* |
| 5 | ↳ **If** | *Matches* **has any value** |
| 6 | ↳↳ **Get Group from Matched Text** | Get **Group At Index** `1` in *Matches* → `Id` |
| 7 | ↳↳ **Add to Variable** | Add `Id` to `IDs` |
| 8 | ↳↳ **Text** | *Repeat Item* ` · ` `Id` (par exemple « Casablanca · 289 ») |
| 9 | ↳↳ **Add to Variable** | Add *Text* to `Films` |

Termine par **End If** et **End Repeat**. Les rappels sans lien de la forme `letterboxd.com/tmdb/289` sont ignorés : c'est le cas des liens Letterboxd classiques, comme `letterboxd.com/film/casablanca`.

### 2.2 Ouvrir la page avec tes films

| # | Action | Réglages |
|---|---|---|
| 10 | **Combine Text** | Combine `IDs` with **Custom** `,` |
| 11 | **URL** | `https://gmjbv.github.io/seances-nantes/?watchlist=` suivi de *Combined Text* |
| 12 | **Open URLs** | *URL* |

> **Test 5.** La page s'ouvre avec le filtre **Mes films** actif et uniquement tes films. `?watchlist=…` disparaît aussitôt de l'adresse, c'est normal. Si aucun de tes films ne passe, la page affiche « Aucun film de ta liste ne passe à ce moment-là. »

### 2.3 Variante : choisir un film dans un menu

Remplace les actions 10 à 12 par celles-ci, ou fais-en un troisième raccourci :

| # | Action | Réglages |
|---|---|---|
| A | **Get Contents of URL** | `https://gmjbv.github.io/seances-nantes/data/nantes_seances_ios.json` |
| B | **Get Dictionary Value** | Get **Value** for `ids_a_l_affiche` in *Contents of URL* → `AlAffiche` |
| C | **Repeat with Each** | item in `Films` |
| D | ↳ **Match Text** | Match `\d+$` in *Repeat Item* |
| E | ↳ **Text** | `,` *Matches* `,` (avec les deux virgules, sans espace) |
| F | ↳ **If** | `AlAffiche` **contains** *Text* |
| G | ↳↳ **Add to Variable** | Add *Repeat Item* to `Choix` |
| | **End If**, puis **End Repeat** | |
| H | **Choose from List** | Choose from `Choix`, **Prompt** : `Quel film ?` |
| I | **Match Text** | Match `\d+$` in *Chosen Item* |
| J | **URL** | `https://gmjbv.github.io/seances-nantes/?film=` suivi de *Matches* |
| K | **Open URLs** | *URL* |

Les virgules de l'action E évitent de confondre le film 28 avec le film 289.

> **Test 6.** Le menu ne propose que tes films à l'affiche. Choisis Casablanca, par exemple : la page affiche son titre, le nombre de séances à venir et les horaires par cinéma et par jour.

---

## 3. En cas de problème

| Ce que tu vois | Quoi faire |
|---|---|
| Une action est introuvable | Cherche un seul mot, par exemple `Reminder`, `Dictionary` ou `Match`. |
| **Get Contents of URL** échoue | Ouvre l'adresse dans Safari pour vérifier la connexion et l'orthographe. |
| Rien n'est créé, sans erreur | Mets **Quick Look** sur `Speciales`. Liste vide : il n'y a pas de séance spéciale à venir. |
| Des rappels en double | Utilise la méthode de repli du §1.3. |
| Pas de date sur le rappel | Mets **Quick Look** sur `Debut` : tu dois voir une date. Sinon, revérifie les actions 9 à 11. |
| L'automatisation demande une confirmation | Reprends l'étape 3 du §1.7 pour ta version d'iOS. |
| Un film retiré de la liste reste sur la page | La page ajoute les films sans jamais en retirer. Touche son étoile pour l'enlever. |

Si un nom diffère sur ton iPhone, envoie-moi une capture : je corrigerai le guide.

## 4. Vie privée

Ta liste reste sur ton téléphone. Les raccourcis lisent seulement un fichier public de ton site. L'adresse `?watchlist=` contient des numéros de films TMDB, sans nom ni donnée personnelle ; ils sont transmis à GitHub, qui héberge la page, au moment de l'ouverture.

## 5. Le fichier lu par les raccourcis

```jsonc
{
  "seances_speciales": [
    {
      "cle": "tmdb11299-cinematographe",
      "titre": "Cowboy Bebop",
      "letterboxd": "https://letterboxd.com/tmdb/11299/",
      "tags_noms": ["rediff"],                     // preview, rediff ou evenement
      "prochaine": { "debut": "2026-12-22T16:15:00+01:00" },
      "notes": "Le Cinématographe — Fin estimée : 18:26\nSéance : mar. 22/12 16:15 (VO)\n…\nClé : tmdb11299-cinematographe"
    }
  ],
  "ids_a_l_affiche": ",22968,1300926,880,"
}
```

Extrait simplifié. Le texte des notes est préparé par le serveur ; quand la prochaine séance change, il change aussi, et c'est ce qui déclenche la mise à jour du rappel.

## Sources

- Apple : [automatisations, iOS 27](https://support.apple.com/guide/shortcuts/add-automations-apdfbdbd7123/ios), [création](https://support.apple.com/guide/shortcuts/create-a-new-personal-automation-apdfbdbd7123/9.0/ios/26) et [exécution sans confirmation, iOS 26](https://support.apple.com/guide/shortcuts/enable-or-disable-a-personal-automation-apd602971e63/9.0/ios/26), [action If](https://support.apple.com/guide/shortcuts/use-if-actions-apd83dcd1b51/ios), [tags dans les actions Reminders](https://support.apple.com/guide/shortcuts/whats-new-in-shortcuts-154-apd50c7a01d3/5.0/ios).
- Matthew Cassinelli, catalogue des actions : [Find Reminders](https://matthewcassinelli.com/actions/find-reminders/), [Add New Reminder](https://matthewcassinelli.com/actions/add-new-reminder/), [Edit Reminder](https://matthewcassinelli.com/actions/edit-reminder/), [Get Details of Reminders](https://matthewcassinelli.com/actions/get-details-of-reminders/), [Match Text](https://matthewcassinelli.com/actions/match-text/), [Get Group from Matched Text](https://matthewcassinelli.com/actions/get-group-from-matched-text/).
- Aucune source trouvée pour le filtre **Notes** de **Find Reminders** ni pour le libellé **Run Immediately**.
