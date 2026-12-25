// Recherche dans les notes (section 22, E62) : un champ, les notes trouvées au fil de
// la frappe, un clic qui mène à l'étoile et ouvre la note. Python cherche avec le même
// index que Claude (section 21) ; rien n'est gardé de ce qui est cherché.
"use strict";

window.RadastraSearch = (function () {
  var texts = {};
  var nodes = Object.create(null);
  var field = null, results = null;
  var timer = null, asked = 0;
  var WAIT_MS = 180; // on attend une petite pause dans la frappe

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text; // E7 : du texte, jamais du HTML
    return node;
  }

  function panel() { return document.getElementById("search"); }
  function toggle() { return document.getElementById("search-toggle"); }

  function go(path) {
    if (window.RadastraGalaxy) window.RadastraGalaxy.focusPath(path);
    // Étoile déjà choisie, ou pas de galaxie (E58) : la note s'ouvre quand même.
    if (nodes[path] && window.RadastraReader && !window.RadastraReader.isOpen()) window.RadastraReader.open(nodes[path]);
  }

  function show(items, query) {
    results.replaceChildren();
    if (!query) return;
    var known = items.filter(function (item) { return nodes[item.path]; });
    if (known.length < items.length) { // notes créées depuis l'ouverture : pas encore d'étoile
      results.appendChild(el("p", "hint", texts.search_newer));
      var reload = el("button", "reload", texts.inbox_refresh);
      reload.type = "button";
      reload.addEventListener("click", function () { window.location.reload(); });
      results.appendChild(reload);
      if (!known.length) return;
    }
    if (!known.length) {
      results.appendChild(el("p", "empty", texts.search_none));
      return;
    }
    var list = el("ul");
    known.forEach(function (item) {
      var row = el("li");
      var button = el("button", "proposal");
      button.type = "button";
      button.appendChild(el("span", "title", item.title));
      button.appendChild(el("span", "meta", nodes[item.path].domain || ""));
      // Ligne trouvée dans les propriétés YAML (« title: … ») : le résumé se lit mieux.
      var line = /^[a-z_]+:/.test(item.line || "") ? nodes[item.path].summary : item.line;
      if (line) button.appendChild(el("span", "summary", line));
      button.addEventListener("click", function () { go(item.path); });
      row.appendChild(button);
      list.appendChild(row);
    });
    results.appendChild(list);
  }

  // `then` : appelé quand la réponse à cette recherche-ci est affichée.
  function ask(then) {
    window.clearTimeout(timer);
    var query = field.value.trim();
    var number = ++asked; // une réponse en retard ne remplace jamais la plus récente
    if (!query) { show([], ""); return; }
    window.RadastraBridge.searchNotes(query).then(function (answer) {
      if (number !== asked) return;
      show((answer && answer.items) || [], query);
      if (then) then();
    }, function () {
      if (number === asked) show([], query);
    });
  }

  function build() {
    var box = panel();
    box.appendChild(el("h2", "", texts.search));
    field = el("input", "search-field");
    field.type = "search";
    field.maxLength = 200;
    field.placeholder = texts.search_hint;
    field.setAttribute("aria-label", texts.search_hint);
    field.spellcheck = false;
    field.addEventListener("input", function () {
      window.clearTimeout(timer);
      timer = window.setTimeout(function () { ask(); }, WAIT_MS);
    });
    field.addEventListener("keydown", function (event) {
      if (event.key !== "Enter") return;
      ask(function () { // Entrée tapée vite : on attend les résultats de ces mots-là
        var first = results.querySelector("button.proposal");
        if (first) first.click();
      });
    });
    box.appendChild(field);
    results = el("div", "search-results");
    results.setAttribute("aria-live", "polite");
    box.appendChild(results);
  }

  function open(value) {
    if (value) { // un seul panneau à la fois (E47) : les autres se ferment avant
      if (!document.getElementById("settings").hidden) document.getElementById("settings-toggle").click();
      if (!document.getElementById("inbox").hidden) document.getElementById("inbox-toggle").click();
      if (window.RadastraReads) window.RadastraReads.close();
      if (window.RadastraConnect) window.RadastraConnect.close();
      if (window.RadastraReader) {
        window.RadastraReader.close();
        if (window.RadastraReader.isOpen()) return; // modification en cours : la question est posée (E43)
      }
    }
    panel().hidden = !value;
    toggle().setAttribute("aria-expanded", String(value));
    if (value) {
      field.focus();
      field.select();
      ask(); // le coffre a pu changer depuis la dernière recherche
    }
  }

  function close() {
    if (!panel().hidden) open(false);
  }

  function init(received, list) {
    texts = received || {};
    (list || []).forEach(function (n) { nodes[n.id] = n; });
    build();
    toggle().textContent = texts.search;
    toggle().title = "Ctrl+F";
    toggle().hidden = false;
    toggle().addEventListener("click", function () { open(panel().hidden); });
    document.getElementById("settings-toggle").addEventListener("click", close);
    document.addEventListener("keydown", function (event) {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "f") {
        event.preventDefault();
        if (!document.getElementById("tour").hidden || !document.getElementById("choose").hidden) return;
        open(true);
      } else if (event.key === "Escape" && !panel().hidden) {
        open(false);
        toggle().focus();
      }
    });
  }

  return { init: init, close: close };
})();
