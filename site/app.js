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
const PEREMPTION_MS = 30 * 60 * 1000; // au retour sur l'onglet, recharge les données plus vieilles que ça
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
  ouverts: new Set(),       // fiches dépliées (le temps de la visite)
  source: "",               // fichier de données
  chargeA: 0,               // horodatage du dernier chargement réussi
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

const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? "s" : ""}`;

/** « samedi 19 décembre » */
function texteJourLong(iso) {
  return new Intl.DateTimeFormat("fr-FR", { timeZone: "UTC", weekday: "long", day: "numeric", month: "long" })
    .format(new Date(`${iso}T00:00:00Z`)).replace(/\b1 /, "1er ");
}

/** N'accepte que les liens https fournis par les sources. */
const lienSur = (url) => (typeof url === "string" && url.startsWith("https://") ? url : null);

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

/** Premier jour ayant une séance avec les filtres actuels (aujourd'hui à défaut). */
function premierJourUtile() {
  const compte = compterParJour();
  return joursDisponibles().find((j) => compte[j]) || aujourdhuiParis();
}

function boutonJour(valeur, nom, numero, { vide = false, titre = null } = {}) {
  return h("button", {
    type: "button", id: `jour-${valeur}`, class: `jour${vide ? " jour--vide" : ""}`, title: titre,
    "aria-pressed": String(!etat.filmCible && etat.jour === valeur),
    onclick: () => { oublierFilmCible(); etat.jour = valeur; rendre(); },
  }, nom, h("b", {}, numero));
}

function rendreJours() {
  const nav = document.getElementById("jours");
  const defilement = nav.scrollLeft;
  const compte = compterParJour();
  const jours = joursDisponibles().map((j, i) => {
    const nom = i === 0 ? "Auj." : i === 1 ? "Demain" : JOURS_COURTS[jourSemaine(j)];
    return boutonJour(j, nom, String(Number(j.slice(8))),
      { vide: !compte[j], titre: `${texteJourLong(j)} : ${pluriel(compte[j] || 0, "séance")}` });
  });
  nav.replaceChildren(boutonJour(SEMAINE, "Semaine", "7 j", { titre: "Les 7 prochains jours" }), ...jours);
  nav.scrollLeft = defilement;
}

// ------------------------------------------------------------------ rendu : fiches film

const libelleTag = (tag, seance) => (tag === "evenement" && seance.evenement) || LIBELLES_TAGS[tag] || tag;

function elementSeance(s) {
  const speciales = (s.tags || []).map((t) => libelleTag(t, s)).join(", ");
  const contenu = [
    h("b", {}, heure(s.debut)),
    s.fin_estimee ? h("span", {}, `fin ${heure(s.fin_estimee)}`) : null,
    h("span", {}, [s.version_detail || s.version, ...(s.formats || [])].join(", ")),
    speciales ? h("span", { class: "seance__speciale" }, speciales) : null,
  ];
  const lien = lienSur(s.reservation);
  return h("li", {}, lien
    ? h("a", { class: "seance", href: lien, target: "_blank", rel: "noopener noreferrer", title: "Réserver" }, contenu)
    : h("div", { class: "seance" }, contenu));
}

function elementSalle(cinema, seances) {
  const c = etat.donnees.cinemas[cinema] || { nom: cinema };
  const precisions = [c.ville, seances.some((s) => s.cinepass) ? "CinéPass" : null].filter(Boolean).join(", ");
  const entete = h("h4", {}, c.nom, precisions ? h("span", {}, `  ${precisions}`) : null);
  const liste = (l) => h("ul", { class: "seances" }, l.map(elementSeance));
  if (etat.jour !== SEMAINE) return h("section", { class: "salle" }, entete, liste(seances));

  const parJour = new Map(); // vue semaine : un bloc par jour
  for (const s of seances) {
    const j = jourDe(s.debut);
    if (!parJour.has(j)) parJour.set(j, []);
    parJour.get(j).push(s);
  }
  return h("section", { class: "salle" }, entete,
    [...parJour].flatMap(([j, l]) => [h("p", { class: "salle__jour" }, texteJour(j)), liste(l)]));
}

function etoile() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const trace = document.createElementNS(ns, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  trace.setAttribute("d", "M12 3l2.7 5.8 6.3.8-4.6 4.3 1.2 6.3L12 17.1l-5.6 3.1 1.2-6.3L3 9.6l6.3-.8z");
  svg.append(trace);
  return svg;
}

function elementAffiche(film) {
  const vide = () => h("div", { class: "affiche affiche--vide", "aria-hidden": "true" }, film.titre);
  const source = lienSur(film.affiche);
  return source
    ? h("img", { class: "affiche", src: source, alt: "", loading: "lazy", decoding: "async", width: "342", height: "513",
                 referrerpolicy: "no-referrer", onerror: (e) => e.currentTarget.replaceWith(vide()) })
    : vide();
}

function elementFilm({ film, salles }) {
  const tmdb = film.tmdb_id ? String(film.tmdb_id) : null;
  const dansListe = !!tmdb && etat.watchlist.has(tmdb);
  const ouvert = !!etat.filmCible || etat.ouverts.has(film.cle);
  const idDetail = `detail-${film.cle}`;
  const seances = salles.flatMap(([, l]) => l);

  const speciales = new Set(seances.flatMap((s) => (s.tags || []).map((t) => libelleTag(t, s))));
  const meta = [texteDuree(film.duree_min), film.annee].filter(Boolean).join(", ");
  const titreOriginal = film.titre_original && normaliser(film.titre_original) !== normaliser(film.titre)
    ? film.titre_original : null;
  const letterboxd = lienSur(film.letterboxd);

  return h("article", { class: `film${ouvert ? " film--ouvert" : ""}` },
    h("div", { class: "film__tete" },
      elementAffiche(film),
      h("div", {},
        h("h3", {}, h("button", {
          type: "button", id: `titre-${film.cle}`, "aria-expanded": String(ouvert), "aria-controls": idDetail,
          onclick: (e) => basculerFiche(film.cle, e.currentTarget),
        }, film.titre)),
        meta ? h("p", { class: "film__meta" }, meta) : null,
        h("div", { class: "etiquettes" },
          salles.filter(([c]) => CINEMAS_TAGUES[c])
            .map(([c]) => h("span", { class: `etiquette etiquette--${c}` }, CINEMAS_TAGUES[c])),
          [...speciales].map((texte) => h("span", { class: "etiquette" }, texte))),
        h("p", { class: "film__resume" }, `${pluriel(seances.length, "séance")}, ${pluriel(salles.length, "cinéma")}`)),
      tmdb ? h("button", {
        type: "button", class: "etoile", id: `etoile-${film.cle}`, "aria-pressed": String(dansListe),
        "aria-label": `${film.titre} dans mes films`, title: dansListe ? "Retirer de mes films" : "Ajouter à mes films",
        onclick: () => basculerWatchlist(tmdb),
      }, etoile()) : null),
    h("div", { class: "film__detail", id: idDetail, hidden: !ouvert },
      h("div", { class: "salles" }, salles.map(([c, l]) => elementSalle(c, l))),
      titreOriginal ? h("p", { class: "film__meta" }, `Titre original : ${titreOriginal}`) : null,
      film.synopsis ? h("p", { class: "synopsis" }, film.synopsis) : null,
      h("div", { class: "film__actions" },
        letterboxd ? h("a", { class: "lien", href: letterboxd, target: "_blank", rel: "noopener" }, "Voir sur Letterboxd") : null,
        etat.filmCible ? null : h("button", { type: "button", class: "lien", onclick: () => masquer(film) }, "Masquer ce film"))),
  );
}

/** Déplie / replie une fiche sans tout redessiner. */
function basculerFiche(cle, bouton) {
  const ouvert = bouton.getAttribute("aria-expanded") !== "true";
  if (ouvert) etat.ouverts.add(cle); else etat.ouverts.delete(cle);
  bouton.setAttribute("aria-expanded", String(ouvert));
  document.getElementById(`detail-${cle}`).hidden = !ouvert;
  const fiche = bouton.closest(".film");
  fiche.classList.toggle("film--ouvert", ouvert);
  // Dans le mur d'affiches, la fiche change de ligne : on la garde sous les yeux
  const { top } = fiche.getBoundingClientRect();
  if (top < 90 || top > window.innerHeight * 0.6) fiche.scrollIntoView({ block: "start" });
}

// ------------------------------------------------------------------ rendu : alertes, filtres, contenu

function rendreAlertes() {
  const d = etat.donnees;
  const messages = [];
  if (d.exemple) messages.push("Données d’exemple : les liens Letterboxd et les ID TMDB sont fictifs.");
  for (const [cle, v] of Object.entries(d.statut_sources || {})) {
    if (!v.statut || v.statut === "ok") continue;
    const nom = (d.cinemas[cle] || {}).nom || cle;
    const quand = v.derniere_reussite ? ` (relevés ${texteMaj(v.derniere_reussite)})` : "";
    messages.push(v.statut === "echec_donnees_conservees"
      ? `${nom} : mise à jour impossible, horaires conservés${quand}.`
      : `${nom} : mise à jour impossible, aucun horaire disponible.`);
  }
  if (Date.now() - new Date(d.mis_a_jour).getTime() > 36 * 3600 * 1000) {
    messages.push("Les données ont plus de 36 h : la mise à jour automatique a peut-être échoué.");
  }
  document.getElementById("alertes").replaceChildren(...messages.map((m) => h("p", { class: "alerte" }, m)));
}

/** Filtres du panneau en service (la version, toujours visible, n'est pas comptée). */
function nbFiltresActifs() {
  const f = etat.filtres;
  return [f.cinemas.length, f.tranches.length, f.type !== "toutes", f.watchlist, f.cinepass].filter(Boolean).length;
}

function rendreFiltres() {
  const f = etat.filtres;
  const presser = (b, actif) => b.setAttribute("aria-pressed", String(actif));
  document.querySelectorAll("#filtre-cinemas button").forEach((b) => presser(b, f.cinemas.includes(b.dataset.valeur)));
  document.querySelectorAll("#filtre-tranches button").forEach((b) => presser(b, f.tranches.includes(b.dataset.valeur)));
  document.querySelectorAll("#filtre-version button").forEach((b) => presser(b, f.version === b.dataset.valeur));
  presser(document.getElementById("filtre-speciales"), f.type === "speciales");
  presser(document.getElementById("filtre-watchlist"), f.watchlist);
  presser(document.getElementById("filtre-cinepass"), f.cinepass);

  const badge = document.getElementById("nb-filtres");
  badge.textContent = String(nbFiltresActifs());
  badge.hidden = nbFiltresActifs() === 0;

  const nbMasques = etat.donnees.films.filter((x) => etat.masques.has(x.cle)).length;
  const masques = document.getElementById("ouvrir-masques");
  masques.textContent = `Films masqués (${nbMasques})`;
  masques.hidden = nbMasques === 0;
}

function messageVide() {
  if (etat.filmCible) return "Ce film n’a plus de séance à venir dans les cinémas suivis.";
  if (etat.filtres.watchlist && !etat.watchlist.size) {
    return "Ta liste est vide. Ajoute des films avec l’étoile, ou lance le raccourci « Mes films à l’affiche ».";
  }
  if (etat.filtres.watchlist) return "Aucun film de ta liste ne passe à ce moment-là.";
  return "Aucune séance pour cette sélection.";
}

function rendreContenu() {
  const visibles = filmsVisibles();
  const nbSeances = visibles.reduce((n, { salles }) => n + salles.reduce((m, [, l]) => m + l.length, 0), 0);
  const cible = etat.filmCible && etat.donnees.films.find((x) => String(x.tmdb_id) === etat.filmCible);

  document.getElementById("intitule").textContent = etat.filmCible
    ? (cible ? cible.titre : "Film introuvable")
    : etat.jour === SEMAINE ? "Les 7 prochains jours" : texteJourLong(etat.jour);
  document.getElementById("bilan").textContent = !visibles.length ? ""
    : etat.filmCible ? `${pluriel(nbSeances, "séance")} à venir`
      : `${pluriel(visibles.length, "film")}, ${pluriel(nbSeances, "séance")}`;
  document.getElementById("quitter-film").hidden = !etat.filmCible;

  const filtre = !etat.filmCible && (nbFiltresActifs() || etat.recherche || etat.filtres.version !== FILTRES_DEFAUT.version);
  document.getElementById("films").replaceChildren(...(visibles.length
    ? visibles.map(elementFilm)
    : [h("div", { class: "vide" }, h("p", {}, messageVide()),
        filtre ? h("button", { type: "button", class: "bouton", onclick: reinitialiser }, "Réinitialiser les filtres") : null)]));
}

function rendre() {
  const focus = document.activeElement && document.activeElement.id;
  rendreFiltres();
  rendreJours();
  rendreContenu();
  stockage.ecrire(CLES.filtres, etat.filtres);
  // Le contenu est recréé : on rend le focus au même bouton (clavier, lecteur d'écran)
  const cible = focus && document.getElementById(focus);
  if (cible && cible !== document.activeElement) cible.focus({ preventScroll: true });
}

/** Message bref en bas d'écran, avec une action facultative. */
let minuterieAnnonce = null;
function annoncer(message, libelle, action) {
  const zone = document.getElementById("annonce");
  const fermer = () => { zone.hidden = true; };
  zone.replaceChildren(h("span", {}, message),
    h("button", { type: "button", class: "lien", onclick: () => { fermer(); action(); } }, libelle));
  zone.hidden = false;
  clearTimeout(minuterieAnnonce);
  minuterieAnnonce = setTimeout(fermer, 6000);
}

// ------------------------------------------------------------------ actions

function basculerWatchlist(tmdb) {
  if (etat.watchlist.has(tmdb)) etat.watchlist.delete(tmdb);
  else etat.watchlist.add(tmdb);
  stockage.ecrire(CLES.watchlist, [...etat.watchlist]);
  rendre();
}

function masquer(film) {
  etat.masques.add(film.cle);
  etat.ouverts.delete(film.cle);
  stockage.ecrire(CLES.masques, [...etat.masques]);
  rendre();
  annoncer(`« ${film.titre} » est masqué.`, "Annuler", () => reafficher(film.cle));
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

/** Sort de la vue « un film » et retire ?film= de l'URL. */
function oublierFilmCible() {
  if (!etat.filmCible) return;
  etat.filmCible = null;
  const url = new URL(window.location.href);
  url.searchParams.delete("film");
  try { window.history.replaceState(null, "", url.pathname + url.search + url.hash); } catch (e) { /* ignoré */ }
}

function quitterFilmCible() {
  oublierFilmCible();
  etat.jour = premierJourUtile();
  rendre();
}

function rendreTiroir() {
  const liste = document.getElementById("liste-masques");
  const films = etat.donnees.films.filter((x) => etat.masques.has(x.cle))
    .sort((a, b) => a.titre.localeCompare(b.titre, "fr"));
  liste.replaceChildren(...(films.length
    ? films.map((x) => h("li", {}, h("span", {}, x.titre),
        h("button", { type: "button", class: "lien", onclick: () => reafficher(x.cle) }, "Réafficher")))
    : [h("li", {}, "Aucun film masqué.")]));
}

/** Un filtre a changé : il s'applique à tous les films, donc on quitte la vue « un film ». */
function filtrer() {
  if (etat.filmCible) quitterFilmCible(); else rendre();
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
  /** Relie un groupe de boutons à une action recevant data-valeur. */
  const groupe = (id, action) => document.getElementById(id).addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (b) { action(b.dataset.valeur); filtrer(); }
  });
  const surClic = (id, action) => document.getElementById(id).addEventListener("click", action);
  const f = () => etat.filtres;
  groupe("filtre-cinemas", (v) => basculer(f().cinemas, v));
  groupe("filtre-tranches", (v) => basculer(f().tranches, v));
  groupe("filtre-version", (v) => { f().version = v; });
  surClic("filtre-speciales", () => { f().type = f().type === "speciales" ? "toutes" : "speciales"; filtrer(); });
  surClic("filtre-watchlist", () => { f().watchlist = !f().watchlist; filtrer(); });
  surClic("filtre-cinepass", () => { f().cinepass = !f().cinepass; filtrer(); });
  surClic("reinitialiser", reinitialiser);
  surClic("quitter-film", quitterFilmCible);

  let minuterie = null;
  document.getElementById("recherche").addEventListener("input", (e) => {
    clearTimeout(minuterie);
    minuterie = setTimeout(() => { etat.recherche = e.target.value.trim(); filtrer(); }, 150);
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

  // Onglet rouvert plus tard : séances passées retirées, données rechargées si besoin
  document.addEventListener("visibilitychange", async () => {
    if (document.visibilityState !== "visible" || !etat.donnees) return;
    if (Date.now() - etat.chargeA > PEREMPTION_MS) {
      try { installer(await charger()); } catch (e) { /* hors ligne : on garde les données affichées */ }
    }
    if (etat.jour !== SEMAINE && etat.jour < aujourdhuiParis()) etat.jour = premierJourUtile();
    rendre();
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
  document.getElementById("films").replaceChildren(h("div", { class: "vide" },
    h("p", {}, message),
    h("button", { type: "button", class: "bouton", onclick: () => window.location.reload() }, "Réessayer")));
}

/** Lit et contrôle le fichier des séances. Lève une erreur au message affichable. */
async function charger() {
  let rep;
  try {
    rep = await fetch(etat.source, { cache: "no-cache" });
  } catch (e) {
    throw new Error("Impossible de joindre le site : vérifie ta connexion puis réessaie.");
  }
  try {
    if (!rep.ok) throw new Error(`HTTP ${rep.status}`);
    const donnees = await rep.json();
    if (!donnees || !Array.isArray(donnees.films) || !donnees.cinemas) throw new Error("format inattendu");
    return donnees;
  } catch (e) {
    throw new Error(`Le fichier des séances est indisponible ou invalide (${e.message}). Réessaie plus tard.`);
  }
}

function installer(donnees) {
  etat.donnees = donnees;
  etat.chargeA = Date.now();
  etat.ordreCinemas = Object.keys(donnees.cinemas);
  etat.filtres.cinemas = etat.filtres.cinemas.filter((c) => donnees.cinemas[c]);
  document.getElementById("maj").textContent = `Mis à jour ${texteMaj(donnees.mis_a_jour)}`;
  construireFiltreCinemas();
  rendreAlertes();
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
  if (!["VO", "VF", "toutes"].includes(etat.filtres.version)) etat.filtres.version = FILTRES_DEFAUT.version;
  etat.source = lireParametresUrl();

  try {
    installer(await charger());
  } catch (e) {
    erreur(e.message);
    return;
  }
  brancherEvenements();
  etat.jour = etat.filmCible ? SEMAINE : premierJourUtile();
  rendre();
}

document.addEventListener("DOMContentLoaded", demarrer);
