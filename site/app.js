/* Séances à Nantes — interface sans framework.
 *
 * Paramètres d'URL :
 *   ?watchlist=123,456   ID TMDB fusionnés dans la watchlist locale (puis retirés de l'URL)
 *   ?film=123            affiche uniquement les séances de ce film (ID TMDB), en vue semaine
 *   ?donnees=exemple     charge data/exemple_seances.json (tests locaux)
 */
"use strict";

const FUSEAU = "Europe/Paris";
const CLES = { masques: "seances.masques", watchlist: "seances.watchlist", filtres: "seances.filtres" };
const FILTRES_DEFAUT = { cinemas: [], version: "VO", tranches: [], type: "toutes", watchlist: false, cinepass: false };
const LIBELLES_TAGS = { preview: "Avant-première", rediff: "Reprise", evenement: "Événement" };
const JOURS_COURTS = ["dim.", "lun.", "mar.", "mer.", "jeu.", "ven.", "sam."];
const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const SEMAINE = "semaine";
// Cinémas signalés par un tag sur la fiche repliée (clé -> libellé court)
const CINEMAS_TAGUES = { pathe_nantes: "Pathé Nantes", cinematographe: "Cinématographe" };

// ------------------------------------------------------------------ stockage local (toujours protégé)

const stockage = {
  lire(cle, defaut) {
    try {
      const brut = window.localStorage.getItem(cle);
      return brut === null ? defaut : JSON.parse(brut);
    } catch (e) {
      return defaut;
    }
  },
  ecrire(cle, valeur) {
    try {
      window.localStorage.setItem(cle, JSON.stringify(valeur));
    } catch (e) {
      /* stockage indisponible (navigation privée, quota) : on continue sans persister */
    }
  },
};

// ------------------------------------------------------------------ état

const etat = {
  donnees: null,
  jour: null,               // "AAAA-MM-JJ" ou SEMAINE
  filtres: { ...FILTRES_DEFAUT },
  recherche: "",
  masques: new Set(),
  watchlist: new Set(),
  filmCible: null,          // ID TMDB (chaîne) si ?film=
  ordreCinemas: [],
  ouverts: new Set(),       // fiches dont les horaires sont dépliés (le temps de la visite)
};

// ------------------------------------------------------------------ utilitaires

/** Crée un élément DOM. Les enfants texte passent par textContent (pas d'injection HTML). */
function h(tag, attrs = {}, ...enfants) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "dataset") Object.assign(el.dataset, v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const e of enfants.flat()) {
    if (e === null || e === undefined || e === false) continue;
    el.append(e instanceof Node ? e : document.createTextNode(String(e)));
  }
  return el;
}

/** Date du jour à Paris, au format AAAA-MM-JJ. */
function aujourdhuiParis(maintenant = new Date()) {
  return new Intl.DateTimeFormat("fr-CA", { timeZone: FUSEAU, year: "numeric", month: "2-digit", day: "2-digit" })
    .format(maintenant);
}

function ajouterJours(iso, n) {
  const [a, m, j] = iso.split("-").map(Number);
  const d = new Date(Date.UTC(a, m - 1, j + n));
  return d.toISOString().slice(0, 10);
}

function jourSemaine(iso) {
  const [a, m, j] = iso.split("-").map(Number);
  return new Date(Date.UTC(a, m - 1, j)).getUTCDay();
}

/** « sam. 19 déc. » */
function texteJour(iso) {
  const [, m, j] = iso.split("-").map(Number);
  return `${JOURS_COURTS[jourSemaine(iso)]} ${j} ${MOIS_COURTS[m - 1]}`;
}

/** Les dates du JSON sont déjà à l'heure de Paris : on lit l'heure directement dans la chaîne. */
const heure = (isoDate) => (isoDate ? isoDate.slice(11, 16).replace(":", "h") : "");
const jourDe = (isoDate) => isoDate.slice(0, 10);

function texteDuree(min) {
  if (!min) return null;
  const hh = Math.floor(min / 60), mm = min % 60;
  return hh ? `${hh} h ${String(mm).padStart(2, "0")}` : `${mm} min`;
}

function normaliser(t) {
  return (t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

function texteMaj(iso) {
  if (!iso) return "date inconnue";
  const d = jourDe(iso);
  const aujourdhui = aujourdhuiParis();
  const prefixe = d === aujourdhui ? "aujourd’hui" : d === ajouterJours(aujourdhui, -1) ? "hier" : `le ${texteJour(d)}`;
  return `${prefixe} à ${heure(iso)}`;
}

// ------------------------------------------------------------------ paramètres d'URL

function lireParametresUrl() {
  const url = new URL(window.location.href);
  const p = url.searchParams;
  let modifie = false;

  if (p.has("watchlist")) {
    const ids = (p.get("watchlist") || "").split(/[,\s]+/).filter((x) => /^\d+$/.test(x));
    ids.forEach((id) => etat.watchlist.add(id));
    stockage.ecrire(CLES.watchlist, [...etat.watchlist]);
    if (ids.length) etat.filtres.watchlist = true; // arrivée depuis le raccourci « Mes films à l'affiche »
    p.delete("watchlist");
    modifie = true;
  }
  if (p.has("film") && /^\d+$/.test(p.get("film"))) {
    etat.filmCible = p.get("film");
  }
  if (modifie) {
    // Nettoie l'URL (la watchlist reste privée, uniquement dans le localStorage)
    const propre = url.pathname + (p.toString() ? `?${p}` : "") + url.hash;
    try { window.history.replaceState(null, "", propre); } catch (e) { /* ignoré */ }
  }
  return p.get("donnees") === "exemple" ? "data/exemple_seances.json" : "data/nantes_seances.json";
}

// ------------------------------------------------------------------ filtrage

function seanceCorrespond(s, cinema, { ignorerJour = false } = {}) {
  const f = etat.filtres;
  if (new Date(s.debut).getTime() < Date.now()) return false; // déjà commencée
  if (etat.filmCible) return true; // vue « un film » : tous les horaires à venir
  if (f.cinemas.length && !f.cinemas.includes(cinema)) return false;
  if (f.version !== "toutes" && s.version !== f.version) return false;
  if (f.tranches.length && !f.tranches.includes(s.tranche)) return false;
  if (f.type === "speciales" && !(s.tags && s.tags.length)) return false;
  if (f.cinepass && !s.cinepass) return false;
  if (!ignorerJour) {
    const j = jourDe(s.debut);
    if (etat.jour === SEMAINE) {
      if (j >= ajouterJours(aujourdhuiParis(), 7)) return false; // 7 prochains jours
    } else if (j !== etat.jour) {
      return false;
    }
  }
  return true;
}

function filmCorrespond(film) {
  if (etat.filmCible) return String(film.tmdb_id) === etat.filmCible;
  if (etat.masques.has(film.cle)) return false;
  if (etat.filtres.watchlist && !(film.tmdb_id && etat.watchlist.has(String(film.tmdb_id)))) return false;
  if (etat.recherche) {
    const q = normaliser(etat.recherche);
    if (!normaliser(film.titre).includes(q) && !normaliser(film.titre_original).includes(q)) return false;
  }
  return true;
}

/** Renvoie [{film, salles: [[cinema, [séances]]], premiere}] trié par première séance. */
function filmsVisibles() {
  const res = [];
  for (const film of etat.donnees.films) {
    if (!filmCorrespond(film)) continue;
    const salles = [];
    for (const cinema of etat.ordreCinemas) {
      const liste = (film.seances[cinema] || []).filter((s) => seanceCorrespond(s, cinema));
      if (liste.length) salles.push([cinema, liste]);
    }
    if (!salles.length) continue;
    const premiere = salles.flatMap(([, l]) => l.map((s) => s.debut)).sort()[0];
    res.push({ film, salles, premiere });
  }
  const dansListe = (x) => (x.film.tmdb_id && etat.watchlist.has(String(x.film.tmdb_id)) ? 0 : 1);
  return res.sort((a, b) => dansListe(a) - dansListe(b) || a.premiere.localeCompare(b.premiere));
}

/** Nombre de séances visibles par jour (avec les filtres actuels, hors choix du jour). */
function compterParJour() {
  const compte = {};
  for (const film of etat.donnees.films) {
    if (!filmCorrespond(film)) continue;
    for (const cinema of etat.ordreCinemas) {
      for (const s of film.seances[cinema] || []) {
        if (seanceCorrespond(s, cinema, { ignorerJour: true })) {
          const j = jourDe(s.debut);
          compte[j] = (compte[j] || 0) + 1;
        }
      }
    }
  }
  return compte;
}

// ------------------------------------------------------------------ rendu : jours

function joursDisponibles() {
  const debut = aujourdhuiParis();
  const fin = (etat.donnees.horizon && etat.donnees.horizon.fin) || ajouterJours(debut, 13);
  const jours = [];
  for (let j = debut; j <= fin && jours.length < 31; j = ajouterJours(j, 1)) jours.push(j);
  return jours;
}

function rendreJours() {
  const nav = document.getElementById("jours");
  const compte = compterParJour();
  nav.replaceChildren(
    ...joursDisponibles().map((j, i) => {
      const nom = i === 0 ? "Aujourd’hui" : i === 1 ? "Demain" : JOURS_COURTS[jourSemaine(j)];
      const n = compte[j] || 0;
      return h("button", {
        type: "button", class: `jour${n ? "" : " vide"}`, "aria-pressed": String(etat.jour === j),
        title: `${n} séance${n > 1 ? "s" : ""}`,
        onclick: () => { etat.jour = j; etat.filmCible = null; rendre(); },
      }, h("small", {}, nom), h("b", {}, texteJour(j).split(" ").slice(1).join(" ")));
    }),
    h("button", {
      type: "button", class: "jour", "aria-pressed": String(etat.jour === SEMAINE),
      onclick: () => { etat.jour = SEMAINE; rendre(); },
    }, h("small", {}, "Vue"), h("b", {}, "Semaine")),
  );
}

// ------------------------------------------------------------------ rendu : fiches film

function badgesSeance(s) {
  const b = [];
  b.push(h("span", { class: `badge${s.version === "VO" ? " badge--vo" : ""}` }, s.version_detail || s.version));
  for (const t of s.tags || []) {
    const texte = t === "evenement" && s.evenement ? s.evenement : LIBELLES_TAGS[t] || t;
    b.push(h("span", { class: `badge badge--${t}` }, texte));
  }
  if (s.cinepass) b.push(h("span", { class: "badge badge--cinepass", title: "Indicatif : exclusions et suppléments non signalés par la source" }, "CinéPass"));
  for (const f of s.formats || []) b.push(h("span", { class: "badge badge--format" }, f));
  return b;
}

function elementSeance(s) {
  const contenu = [
    h("span", { class: "seance__heure" }, heure(s.debut),
      s.fin_estimee ? h("span", { class: "seance__fin" }, ` → ${heure(s.fin_estimee)}`) : null),
    h("span", { class: "seance__infos" }, badgesSeance(s)),
  ];
  const cls = `seance${s.tags && s.tags.length ? " seance--speciale" : ""}`;
  const titre = s.fin_estimee ? `Fin estimée vers ${heure(s.fin_estimee)}` : "Durée inconnue";
  return h("li", {}, s.reservation
    ? h("a", { class: cls, href: s.reservation, target: "_blank", rel: "noopener noreferrer", title: `${titre} — réserver` }, contenu)
    : h("span", { class: cls, title: titre }, contenu));
}

function elementSalle(cinema, seances) {
  const c = etat.donnees.cinemas[cinema] || { nom: cinema };
  const entete = h("h3", {}, c.nom, c.ville ? h("span", { class: "ville" }, ` · ${c.ville}`) : null);
  if (etat.jour !== SEMAINE && !etat.filmCible) {
    return h("div", { class: "salle" }, entete, h("ul", { class: "seances" }, seances.map(elementSeance)));
  }
  // Vue semaine : regroupement par jour
  const parJour = new Map();
  for (const s of seances) {
    const j = jourDe(s.debut);
    if (!parJour.has(j)) parJour.set(j, []);
    parJour.get(j).push(s);
  }
  return h("div", { class: "salle" }, entete,
    [...parJour].map(([j, l]) => h("div", { class: "jour-semaine" },
      h("span", {}, texteJour(j)), h("ul", { class: "seances" }, l.map(elementSeance)))));
}

function elementFilm({ film, salles }) {
  const tmdb = film.tmdb_id ? String(film.tmdb_id) : null;
  const dansListe = tmdb && etat.watchlist.has(tmdb);
  const tags = new Map();
  for (const [, l] of salles) for (const s of l) for (const t of s.tags || []) {
    if (!tags.has(t)) tags.set(t, t === "evenement" && s.evenement ? s.evenement : LIBELLES_TAGS[t]);
  }
  const meta = [texteDuree(film.duree_min), film.annee,
    film.titre_original && normaliser(film.titre_original) !== normaliser(film.titre) ? film.titre_original : null]
    .filter(Boolean).join(" · ");

  const affiche = film.affiche
    ? h("img", { class: "affiche", src: film.affiche, alt: `Affiche : ${film.titre}`, loading: "lazy", decoding: "async",
                 width: "112", height: "168", referrerpolicy: "no-referrer" })
    : h("div", { class: "affiche affiche--vide", "aria-hidden": "true" }, "🎬");

  // Horaires repliés par défaut : un clic sur le titre les déplie (toujours dépliés avec ?film=)
  const ouvert = !!etat.filmCible || etat.ouverts.has(film.cle);
  const idHoraires = `horaires-${film.cle}`;
  const nbSeances = salles.reduce((n, [, l]) => n + l.length, 0);
  const resume = `${nbSeances} séance${nbSeances > 1 ? "s" : ""} · ${salles.length} cinéma${salles.length > 1 ? "s" : ""}`;
  const cinemasTagues = salles.map(([c]) => c).filter((c) => CINEMAS_TAGUES[c]);

  return h("article", { class: `film${dansListe ? " film--liste" : ""}${ouvert ? " film--ouvert" : ""}`, id: `film-${film.cle}` },
    affiche,
    h("div", { class: "film__corps" },
      h("h2", { class: "film__titre" },
        h("button", {
          type: "button", class: "film__bascule", "aria-expanded": String(ouvert), "aria-controls": idHoraires,
          onclick: (e) => basculerHoraires(film.cle, e.currentTarget),
        }, film.titre, h("span", { class: "film__resume" }, resume))),
      meta ? h("p", { class: "film__meta" }, meta) : null,
      h("div", { class: "film__badges" },
        dansListe ? h("span", { class: "badge badge--liste" }, "⭐ Dans ma liste") : null,
        cinemasTagues.map((c) => h("span", { class: `badge badge--salle badge--${c}` }, CINEMAS_TAGUES[c])),
        [...tags].map(([t, texte]) => h("span", { class: `badge badge--${t}` }, texte))),
      film.synopsis ? h("details", { class: "synopsis" }, h("summary", {}, "Synopsis"), h("p", {}, film.synopsis)) : null,
      h("div", { class: "film__actions" },
        film.letterboxd ? h("a", { class: "action action--lb", href: film.letterboxd, target: "_blank", rel: "noopener" }, "Letterboxd ↗") : null,
        tmdb ? h("button", {
          type: "button", class: "action action--liste", "aria-pressed": String(!!dansListe),
          onclick: () => basculerWatchlist(tmdb),
        }, dansListe ? "★ Retirer de ma liste" : "☆ Ajouter à ma liste") : null,
        etat.filmCible ? null : h("button", { type: "button", class: "action", onclick: () => masquer(film.cle) }, "Masquer ce film")),
    ),
    h("div", { class: "horaires", id: idHoraires, hidden: !ouvert }, salles.map(([c, l]) => elementSalle(c, l))),
  );
}

/** Déplie / replie les horaires d'une fiche sans tout redessiner. */
function basculerHoraires(cle, bouton) {
  const ouvert = !etat.ouverts.has(cle);
  if (ouvert) etat.ouverts.add(cle); else etat.ouverts.delete(cle);
  bouton.setAttribute("aria-expanded", String(ouvert));
  document.getElementById(`horaires-${cle}`).hidden = !ouvert;
  bouton.closest(".film").classList.toggle("film--ouvert", ouvert);
}

// ------------------------------------------------------------------ rendu : alertes, compteurs, contenu

function rendreAlertes() {
  const d = etat.donnees;
  const zone = document.getElementById("alertes");
  const alertes = [];
  if (d.exemple) alertes.push(h("p", { class: "alerte alerte--info" }, "Données d’exemple : les liens Letterboxd et les ID TMDB sont fictifs."));
  const enEchec = Object.entries(d.statut_sources || {}).filter(([, v]) => v.statut && v.statut !== "ok");
  for (const [cle, v] of enEchec) {
    const nom = (d.cinemas[cle] || {}).nom || cle;
    const quand = v.derniere_reussite ? ` (données du ${texteMaj(v.derniere_reussite)})` : "";
    alertes.push(h("p", { class: "alerte" }, v.statut === "echec_donnees_conservees"
      ? `${nom} : mise à jour impossible, horaires conservés${quand}.`
      : `${nom} : mise à jour impossible, aucun horaire disponible.`));
  }
  const age = Date.now() - new Date(d.mis_a_jour).getTime();
  if (age > 36 * 3600 * 1000) alertes.push(h("p", { class: "alerte" }, "Les données ont plus de 36 h : la mise à jour automatique a peut-être échoué."));
  zone.replaceChildren(...alertes);
}

function rendreCompteurs() {
  const f = etat.filtres;
  const n = (f.cinemas.length ? 1 : 0) + (f.version !== FILTRES_DEFAUT.version ? 1 : 0) + (f.tranches.length ? 1 : 0)
    + (f.type !== "toutes" ? 1 : 0) + (f.watchlist ? 1 : 0) + (f.cinepass ? 1 : 0);
  const badge = document.getElementById("nb-filtres");
  badge.textContent = String(n);
  badge.hidden = n === 0;

  const presents = new Set(etat.donnees.films.map((x) => x.cle));
  const nbMasques = [...etat.masques].filter((c) => presents.has(c)).length;
  document.getElementById("nb-masques").textContent = String(nbMasques);
  document.getElementById("ouvrir-masques").hidden = nbMasques === 0;
}

function rendreFiltres() {
  const f = etat.filtres;
  document.querySelectorAll("#filtre-cinemas button").forEach((b) => b.setAttribute("aria-pressed", String(f.cinemas.includes(b.dataset.valeur))));
  document.querySelectorAll("#filtre-tranches button").forEach((b) => b.setAttribute("aria-pressed", String(f.tranches.includes(b.dataset.valeur))));
  document.querySelectorAll("#filtre-version button").forEach((b) => b.setAttribute("aria-checked", String(f.version === b.dataset.valeur)));
  document.querySelectorAll("#filtre-type button").forEach((b) => b.setAttribute("aria-checked", String(f.type === b.dataset.valeur)));
  document.getElementById("filtre-watchlist").setAttribute("aria-pressed", String(f.watchlist));
  document.getElementById("filtre-cinepass").setAttribute("aria-pressed", String(f.cinepass));
}

function rendreContenu() {
  const main = document.getElementById("contenu");
  const visibles = filmsVisibles();
  const blocs = [];

  if (etat.filmCible) {
    const film = etat.donnees.films.find((x) => String(x.tmdb_id) === etat.filmCible);
    blocs.push(h("div", { class: "bandeau-film" },
      h("span", {}, film ? `Toutes les séances à venir de « ${film.titre} »` : "Ce film n’est pas (ou plus) à l’affiche."),
      h("button", { type: "button", class: "reinitialiser", onclick: quitterFilmCible }, "Voir tous les films")));
  }

  if (!visibles.length && !etat.filmCible) {
    const filtresActifs = document.getElementById("nb-filtres").hidden === false || etat.recherche;
    let message = "Aucune séance pour cette sélection.";
    if (etat.filtres.watchlist && !etat.watchlist.size) {
      message = "Ta liste est vide : lance le raccourci « Mes films à l’affiche » ou ajoute des films avec ☆.";
    } else if (etat.filtres.watchlist) {
      message = "Aucun film de ta liste n’a de séance pour cette sélection.";
    }
    blocs.push(h("div", { class: "etat" }, h("p", {}, message),
      filtresActifs ? h("button", { type: "button", class: "reinitialiser", onclick: reinitialiser }, "Réinitialiser les filtres") : null));
  }
  blocs.push(...visibles.map(elementFilm));
  main.replaceChildren(...blocs);
}

function rendre() {
  rendreFiltres();
  rendreCompteurs();
  rendreJours();
  rendreContenu();
  stockage.ecrire(CLES.filtres, etat.filtres);
}

// ------------------------------------------------------------------ actions

function basculerWatchlist(tmdb) {
  if (etat.watchlist.has(tmdb)) etat.watchlist.delete(tmdb);
  else etat.watchlist.add(tmdb);
  stockage.ecrire(CLES.watchlist, [...etat.watchlist]);
  rendre();
}

function masquer(cle) {
  etat.masques.add(cle);
  stockage.ecrire(CLES.masques, [...etat.masques]);
  rendre();
}

function reafficher(cle) {
  etat.masques.delete(cle);
  stockage.ecrire(CLES.masques, [...etat.masques]);
  rendre();
  rendreTiroir();
}

function reinitialiser() {
  etat.filtres = { ...FILTRES_DEFAUT, cinemas: [], tranches: [] };
  etat.recherche = "";
  document.getElementById("recherche").value = "";
  rendre();
}

function quitterFilmCible() {
  etat.filmCible = null;
  const url = new URL(window.location.href);
  url.searchParams.delete("film");
  try { window.history.replaceState(null, "", url.pathname + (url.search || "") + url.hash); } catch (e) { /* ignoré */ }
  etat.jour = aujourdhuiParis();
  rendre();
}

function rendreTiroir() {
  const liste = document.getElementById("liste-masques");
  const films = etat.donnees.films.filter((x) => etat.masques.has(x.cle))
    .sort((a, b) => a.titre.localeCompare(b.titre, "fr"));
  liste.replaceChildren(...(films.length
    ? films.map((x) => h("li", {}, h("span", {}, x.titre),
        h("button", { type: "button", class: "action", onclick: () => reafficher(x.cle) }, "Réafficher")))
    : [h("li", {}, "Aucun film masqué.")]));
}

function basculer(tableau, valeur) {
  const i = tableau.indexOf(valeur);
  if (i >= 0) tableau.splice(i, 1); else tableau.push(valeur);
}

function brancherEvenements() {
  document.getElementById("bouton-filtres").addEventListener("click", (e) => {
    const panneau = document.getElementById("filtres");
    panneau.hidden = !panneau.hidden;
    e.currentTarget.setAttribute("aria-expanded", String(!panneau.hidden));
  });
  document.getElementById("filtre-cinemas").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    basculer(etat.filtres.cinemas, b.dataset.valeur); rendre();
  });
  document.getElementById("filtre-tranches").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    basculer(etat.filtres.tranches, b.dataset.valeur); rendre();
  });
  document.getElementById("filtre-version").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    etat.filtres.version = b.dataset.valeur; rendre();
  });
  document.getElementById("filtre-type").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    etat.filtres.type = b.dataset.valeur; rendre();
  });
  document.getElementById("filtre-watchlist").addEventListener("click", () => { etat.filtres.watchlist = !etat.filtres.watchlist; rendre(); });
  document.getElementById("filtre-cinepass").addEventListener("click", () => { etat.filtres.cinepass = !etat.filtres.cinepass; rendre(); });
  document.getElementById("reinitialiser").addEventListener("click", reinitialiser);

  let minuterie = null;
  document.getElementById("recherche").addEventListener("input", (e) => {
    clearTimeout(minuterie);
    minuterie = setTimeout(() => { etat.recherche = e.target.value.trim(); rendre(); }, 150);
  });

  const tiroir = document.getElementById("tiroir-masques");
  document.getElementById("ouvrir-masques").addEventListener("click", () => {
    rendreTiroir();
    if (typeof tiroir.showModal === "function") tiroir.showModal(); else tiroir.setAttribute("open", "");
  });
  document.getElementById("fermer-masques").addEventListener("click", () => tiroir.close ? tiroir.close() : tiroir.removeAttribute("open"));
  tiroir.addEventListener("click", (e) => { if (e.target === tiroir) tiroir.close(); }); // clic sur le fond
  document.getElementById("tout-reafficher").addEventListener("click", () => {
    etat.masques.clear(); stockage.ecrire(CLES.masques, []); rendre(); rendreTiroir();
  });
}

// ------------------------------------------------------------------ démarrage

function construireFiltreCinemas() {
  const zone = document.getElementById("filtre-cinemas");
  zone.replaceChildren(...etat.ordreCinemas.map((cle) =>
    h("button", { type: "button", dataset: { valeur: cle } }, etat.donnees.cinemas[cle].nom)));
}

function erreur(message) {
  document.getElementById("maj").textContent = "";
  document.getElementById("contenu").replaceChildren(h("div", { class: "etat" },
    h("p", {}, message),
    h("button", { type: "button", class: "reinitialiser", onclick: () => window.location.reload() }, "Réessayer")));
}

async function demarrer() {
  // Préférences locales
  const masques = stockage.lire(CLES.masques, []);
  const watchlist = stockage.lire(CLES.watchlist, []);
  const filtres = stockage.lire(CLES.filtres, null);
  if (Array.isArray(masques)) masques.forEach((c) => etat.masques.add(String(c)));
  if (Array.isArray(watchlist)) watchlist.forEach((c) => etat.watchlist.add(String(c)));
  if (filtres && typeof filtres === "object") {
    etat.filtres = { ...FILTRES_DEFAUT, ...filtres,
      cinemas: Array.isArray(filtres.cinemas) ? filtres.cinemas : [],
      tranches: Array.isArray(filtres.tranches) ? filtres.tranches : [] };
  }
  const source = lireParametresUrl();
  brancherEvenements();

  let rep, donnees;
  try {
    rep = await fetch(source, { cache: "no-cache" });
  } catch (e) {
    erreur("Impossible de joindre le site : vérifie ta connexion puis réessaie.");
    return;
  }
  try {
    if (!rep.ok) throw new Error(`HTTP ${rep.status}`);
    donnees = await rep.json();
    if (!donnees || !Array.isArray(donnees.films) || !donnees.cinemas) throw new Error("format inattendu");
  } catch (e) {
    erreur(`Le fichier des séances est indisponible ou invalide (${e.message}). Réessaie plus tard.`);
    return;
  }

  etat.donnees = donnees;
  etat.ordreCinemas = Object.keys(donnees.cinemas);
  etat.filtres.cinemas = etat.filtres.cinemas.filter((c) => donnees.cinemas[c]);
  etat.jour = etat.filmCible ? SEMAINE : aujourdhuiParis();
  document.getElementById("maj").textContent = `Mis à jour ${texteMaj(donnees.mis_a_jour)}`;
  construireFiltreCinemas();
  rendreAlertes();
  rendre();
}

document.addEventListener("DOMContentLoaded", demarrer);
