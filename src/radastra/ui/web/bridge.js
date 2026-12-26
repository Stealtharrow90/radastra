// Pont entre la page et Radastra (section 22, E2).
//
// Seul fichier à changer le jour où la fenêtre passera de pywebview à Tauri
// (étape 8) : la galaxie ne connaît que getGraph(), getInbox(), getReads(), getNote(), saveNote(),
// openExample(), openReal(), resetExample(), openConfigFolder() et openReleases().
"use strict";

// Heure locale avec son fuseau (« 2026-12-08T15:52:00+01:00 »), comme l'écrit le serveur.
function localIso(date) {
  function two(n) { return String(Math.abs(n)).padStart(2, "0"); }
  var offset = -date.getTimezoneOffset();
  return date.getFullYear() + "-" + two(date.getMonth() + 1) + "-" + two(date.getDate()) + "T" +
    two(date.getHours()) + ":" + two(date.getMinutes()) + ":" + two(date.getSeconds()) +
    (offset >= 0 ? "+" : "-") + two(Math.trunc(offset / 60)) + ":" + two(offset % 60);
}

window.RadastraBridge = {
  // Données de la galaxie : { nodes, links, domains, texts }.
  getGraph: function () {
    // Dans la fenêtre pywebview : l'objet window.pywebview.api apparaît après
    // l'événement « pywebviewready ».
    if (window.pywebview && window.pywebview.api && window.pywebview.api.get_graph) {
      return window.pywebview.api.get_graph();
    }
    // Page de démonstration (demo.html) : coffre inventé, jamais de vraies notes.
    if (window.RADASTRA_DEMO) {
      return Promise.resolve(window.RADASTRA_DEMO);
    }
    return new Promise(function (resolve) {
      window.addEventListener("pywebviewready", function () {
        resolve(window.pywebview.api.get_graph());
      }, { once: true });
    });
  },

  // Propositions en attente (E36) : { folder, items, unavailable, more }.
  // Appelé après getGraph() : l'objet de pywebview est alors déjà prêt.
  getInbox: function () {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.get_inbox) {
      return window.pywebview.api.get_inbox();
    }
    if (window.RADASTRA_DEMO) {
      return Promise.resolve(window.RADASTRA_DEMO.inbox || { folder: "_a_valider", items: [], unavailable: false, more: 0 });
    }
    return Promise.reject(new Error("pywebview"));
  },

  // Lectures récentes de Claude (E38) : { enabled, items, window_minutes }.
  getReads: function () {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.get_reads) {
      return window.pywebview.api.get_reads();
    }
    if (window.RADASTRA_DEMO) {
      // Démo : les lectures sont datées « il y a n minutes », recalculées à chaque appel.
      var demo = window.RADASTRA_DEMO.reads || [];
      return Promise.resolve({
        enabled: true,
        window_minutes: 120,
        items: demo.map(function (item) {
          return { path: item.path, mode: item.mode, tokens: item.tokens,
            time: localIso(new Date(Date.now() - item.ago_minutes * 60000)) };
        }),
      });
    }
    return Promise.reject(new Error("pywebview"));
  },

  // Texte d'une note de la galaxie (E41) : { found, path, body, truncated, version, editable }.
  getNote: function (path) {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.get_note) {
      return window.pywebview.api.get_note(path);
    }
    if (window.RADASTRA_DEMO) {
      var bodies = window.RADASTRA_DEMO.bodies || {};
      if (!Object.prototype.hasOwnProperty.call(bodies, path)) return Promise.resolve({ found: false });
      return Promise.resolve({ found: true, path: path, body: bodies[path], truncated: false,
        version: "demo", editable: true });
    }
    return Promise.reject(new Error("pywebview"));
  },

  // Seule écriture de la fenêtre (E43) : { saved, version, updated } ou { saved: false, reason }.
  // Démo : le texte change en mémoire seulement, aucun fichier n'est écrit.
  saveNote: function (path, body, version) {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.save_note) {
      return window.pywebview.api.save_note(path, body, version);
    }
    if (window.RADASTRA_DEMO) {
      var bodies = window.RADASTRA_DEMO.bodies || {};
      if (!Object.prototype.hasOwnProperty.call(bodies, path)) return Promise.resolve({ saved: false, reason: "missing" });
      bodies[path] = body.replace(/\r\n?/g, "\n").replace(/^\n+|\n+$/g, "");
      return Promise.resolve({ saved: true, version: "demo", updated: null });
    }
    return Promise.reject(new Error("pywebview"));
  },

  // Coffre d'exemple (K10, K12) : { ok }. Absents de la démo, qui n'a qu'un coffre.
  // Recherche dans les notes (E62) ; la démo cherche dans ses propres textes.
  searchNotes: function (query) {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.search_notes) {
      return window.pywebview.api.search_notes(String(query));
    }
    var demo = window.RADASTRA_DEMO || {}, bodies = demo.bodies || {};
    function fold(text) { return String(text).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }
    var words = fold(query).split(/[^\p{L}\p{N}_]+/u).filter(Boolean);
    var items = !words.length ? [] : (demo.nodes || []).filter(function (n) {
      var text = fold(n.title + " " + (bodies[n.id] || ""));
      return words.every(function (word) { return text.indexOf(word) >= 0; });
    }).sort(function (a, b) {
      function inTitle(n) { return words.some(function (word) { return fold(n.title).indexOf(word) >= 0; }) ? 0 : 1; }
      return inTitle(a) - inTitle(b);
    }).slice(0, 10).map(function (n) {
      var line = (bodies[n.id] || "").split("\n").find(function (row) { return fold(row).indexOf(words[0]) >= 0; });
      return { path: n.id, title: n.title, line: (line || "").trim().slice(0, 200) };
    });
    return Promise.resolve({ items: items });
  },

  // Branchement à Claude (section 30) ; absent de la démo.
  getConnection: function () {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.get_connection) {
      return window.pywebview.api.get_connection();
    }
    return Promise.reject(new Error("pywebview"));
  },
  connectClaude: function () { return window.RadastraBridge._call("connect_claude"); },

  openExample: function () { return window.RadastraBridge._call("open_example"); },
  openReal: function () { return window.RadastraBridge._call("open_real"); },
  resetExample: function () { return window.RadastraBridge._call("reset_example"); },
  // Visite guidée, dernière étape (E51) : ouvre le dossier de Radastra dans l'explorateur.
  openConfigFolder: function () { return window.RadastraBridge._call("open_config_folder"); },
  // Page des versions, dans le navigateur (E61) : l'adresse est fixée par Python.
  openReleases: function () { return window.RadastraBridge._call("open_releases"); },
  // Valider une proposition (V1 à V7) : { status }. La page ne donne qu'un nom de la liste de la boîte.
  // correction : null, ou { title, body, version } (V9, V10) ; confirmed : « Garder quand même » (V12).
  keepProposal: function (file, domain, newDomain, correction, confirmed) {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.keep_proposal) {
      // Avec un titre : une correction. Sans titre : seulement les empreintes de ce qui a été montré.
      var fixed = !correction ? null : correction.title === undefined
        ? { version: String(correction.version), note: String(correction.note || "") }
        : { title: String(correction.title), body: String(correction.body), version: String(correction.version) };
      return window.pywebview.api.keep_proposal(String(file), String(domain), newDomain === true, fixed,
        confirmed === true);
    }
    return Promise.resolve({ status: "refused", reason: "failed" });
  },
  refuseProposal: function (file) {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.refuse_proposal) {
      return window.pywebview.api.refuse_proposal(String(file));
    }
    return Promise.resolve({ status: "refused", reason: "failed" });
  },
  // Coller une réponse de Claude (C1 à C11) : { status, added, skipped, refused, sensitive }.
  pasteProposals: function (text) {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.paste_proposals) {
      return window.pywebview.api.paste_proposals(String(text));
    }
    return Promise.resolve({ status: "failed", added: 0 });
  },
  // Choisir son coffre (J1 à J8) : { status }. Le dossier vient du sélecteur du système, jamais de la page.
  chooseVault: function () { return window.RadastraBridge._call("choose_vault"); },
  confirmVault: function (starter) {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.confirm_vault) {
      return window.pywebview.api.confirm_vault(starter === true);
    }
    return Promise.resolve({ status: "failed" });
  },

  _call: function (name) {
    if (window.pywebview && window.pywebview.api && window.pywebview.api[name]) {
      return window.pywebview.api[name]();
    }
    return Promise.resolve({ ok: false });
  },
};
