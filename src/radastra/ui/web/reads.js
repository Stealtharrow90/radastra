// « Ce que Claude a lu » (section 22, E38) : les notes que Claude a lues depuis
// 2 heures, en direct. Le serveur MCP les note dans un petit fichier (E37) ; la
// fenêtre le relit toutes les quelques secondes tant qu'elle est visible, allume
// les étoiles lues dans la galaxie et en montre la liste ici.
//
// Lecture seule. Les chemins viennent d'un fichier : ils sont posés comme du
// texte (textContent), jamais comme du HTML (E7).
"use strict";

window.RadastraReads = (function () {
  var texts = {};
  var titles = Object.create(null); // titre de chaque note, d'après la galaxie
  var last = { enabled: true, items: [], window_minutes: 120 };
  var POLL_MS = 5000;

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text; // E7 : du texte, jamais du HTML
    return node;
  }

  function panel() { return document.getElementById("reads"); }
  function toggle() { return document.getElementById("reads-toggle"); }

  // Une étoile par note : une note lue trois fois compte une fois.
  function latestByPath(items) {
    var seen = Object.create(null), list = [];
    items.forEach(function (item) {
      if (seen[item.path]) {
        seen[item.path].tokens += item.tokens;
        seen[item.path].count += 1;
        return;
      }
      seen[item.path] = { path: item.path, time: item.time, mode: item.mode, tokens: item.tokens, count: 1 };
      list.push(seen[item.path]);
    });
    return list;
  }

  function setCount(count) {
    toggle().textContent = texts.reads + " (" + count + ")";
  }

  function hourOf(value) {
    return window.RadastraDates ? window.RadastraDates.formatTime(value) : ""; // E45
  }

  function showList() {
    var box = panel();
    box.replaceChildren();
    box.appendChild(el("h2", "", texts.reads));
    box.appendChild(el("p", "hint", texts.reads_hint));
    if (!last.enabled) {
      box.appendChild(el("p", "empty", texts.reads_off));
      return;
    }
    var notes = latestByPath(last.items);
    if (!notes.length) {
      box.appendChild(el("p", "empty", texts.reads_empty));
      return;
    }
    var list = el("ul");
    notes.forEach(function (note) {
      var row = el("li");
      var button = el("button", "proposal");
      button.type = "button";
      button.appendChild(el("span", "title", titles[note.path] || note.path));
      var mode = note.mode === "http" ? texts.reads_remote : texts.reads_desktop;
      var parts = [hourOf(note.time), mode, texts.reads_tokens.replace("{tokens}", note.tokens)];
      if (note.count > 1) parts.push("× " + note.count);
      button.appendChild(el("span", "meta", parts.filter(Boolean).join(" · ")));
      button.addEventListener("click", function () {
        if (window.RadastraGalaxy) window.RadastraGalaxy.focusPath(note.path);
      });
      row.appendChild(button);
      list.appendChild(row);
    });
    box.appendChild(list);
    var total = last.items.reduce(function (sum, item) { return sum + item.tokens; }, 0);
    var totalLine = box.appendChild(el("p", "hint", texts.reads_total.replace("{tokens}", total)));
    if (window.RadastraHelp) window.RadastraHelp.attach(totalLine, "tokens"); // E48
  }

  function apply(data) {
    last = data;
    var notes = last.enabled ? latestByPath(last.items) : [];
    setCount(notes.length);
    if (window.RadastraGalaxy) window.RadastraGalaxy.setReads(last.enabled ? last.items : [], last.window_minutes);
    if (!panel().hidden) showList();
  }

  function refresh() {
    if (document.hidden) return; // fenêtre réduite : rien n'est lu
    window.RadastraBridge.getReads().then(apply).catch(function () {});
  }

  function open(value) {
    if (value) {
      // Un seul panneau à la fois, à droite. Les autres sont fermés AVANT d'ouvrir
      // celui-ci : fermer les réglages ferme aussi ce panneau s'il est déjà ouvert.
      var settings = document.getElementById("settings");
      if (!settings.hidden) document.getElementById("settings-toggle").click();
      if (!document.getElementById("inbox").hidden) document.getElementById("inbox-toggle").click();
      if (window.RadastraReader) window.RadastraReader.close();
      if (window.RadastraSearch) window.RadastraSearch.close();
      if (window.RadastraConnect) window.RadastraConnect.close();
    }
    panel().hidden = !value;
    toggle().setAttribute("aria-expanded", String(value));
    if (value) {
      showList();
      refresh();
    }
  }

  function close() {
    if (!panel().hidden) open(false);
  }

  function init(received, nodes) {
    texts = received || {};
    (nodes || []).forEach(function (n) { titles[n.id] = n.title; });
    setCount(0);
    toggle().hidden = false;
    toggle().addEventListener("click", function () { open(panel().hidden); });
    document.getElementById("settings-toggle").addEventListener("click", close);
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !panel().hidden) {
        open(false);
        toggle().focus();
      }
    });
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    window.setInterval(refresh, POLL_MS);
    refresh();
  }

  return { init: init, refresh: refresh, close: close };
})();
