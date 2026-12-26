// Brancher Radastra à Claude (section 30) : la fenêtre dit si Claude de bureau connaît
// Radastra, l'y ajoute au clic, et donne la commande à copier pour Claude Code et les
// autres assistants. Python trouve les fichiers et les programmes ; la page ne choisit rien.
"use strict";

window.RadastraConnect = (function () {
  var texts = {};

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text; // E7 : du texte, jamais du HTML
    return node;
  }

  function panel() { return document.getElementById("connect"); }
  function toggle() { return document.getElementById("connect-toggle"); }

  function copyRow(box, label, value) {
    box.appendChild(el("p", "step", label));
    var area = el("textarea", "edit-body copy-line");
    area.readOnly = true;
    area.value = value;
    area.rows = 2;
    area.setAttribute("aria-label", label);
    box.appendChild(area);
    var tools = el("div", "edit-tools");
    var copy = el("button", "", texts.connect_copy);
    copy.type = "button";
    copy.addEventListener("click", function () {
      function done() { copy.textContent = texts.connect_copied; }
      function byHand() { area.focus(); area.select(); copy.textContent = texts.connect_copy_failed; }
      if (!navigator.clipboard) { byHand(); return; }
      navigator.clipboard.writeText(value).then(done, byHand);
    });
    tools.appendChild(copy);
    box.appendChild(tools);
  }

  // Bouton de la barre : seulement quand il y a quelque chose à faire (B8).
  function showToggle(state) {
    toggle().hidden = state.desktop !== "off" && state.desktop !== "broken";
  }

  function show(state, message) {
    var box = panel();
    box.replaceChildren();
    box.appendChild(el("h2", "", texts.connect));
    if (state.desktop === "no_vault" || state.desktop === "temporary") {
      box.appendChild(el("p", "", texts["connect_" + state.desktop]));
      return;
    }
    box.appendChild(el("h3", "", "Claude Desktop"));
    if (message) box.appendChild(el("p", "notice" + (message.error ? " error" : ""), message.text));
    else box.appendChild(el("p", "", texts["connect_" + state.desktop]));
    if (state.desktop === "off" || state.desktop === "broken") {
      box.appendChild(el("p", "hint", texts.connect_what.replace("{path}", state.path)));
      var bar = el("div", "actions");
      var go = el("button", "keep", texts.connect_go);
      go.type = "button";
      go.addEventListener("click", function () {
        go.disabled = true;
        window.RadastraBridge.connectClaude().then(function (result) {
          var ok = !!(result && result.ok);
          var next = result && result.desktop ? result : state;
          showToggle(next);
          show(next, { text: ok ? texts.connect_done : texts.connect_failed, error: !ok });
        }, function () { show(state, { text: texts.connect_failed, error: true }); });
      });
      bar.appendChild(go);
      box.appendChild(bar);
    }
    box.appendChild(el("h3", "", "Claude Code"));
    copyRow(box, texts.connect_code, state.code);
    box.appendChild(el("h3", "", texts.connect_other));
    copyRow(box, texts.connect_other_hint, state.command);
  }

  function refresh(render) {
    return window.RadastraBridge.getConnection().then(function (state) {
      showToggle(state);
      if (render) show(state);
    }).catch(function () {});
  }

  function open(value) {
    if (value) { // un seul panneau à la fois (E47)
      if (!document.getElementById("settings").hidden) document.getElementById("settings-toggle").click();
      if (!document.getElementById("inbox").hidden) document.getElementById("inbox-toggle").click();
      if (window.RadastraReads) window.RadastraReads.close();
      if (window.RadastraSearch) window.RadastraSearch.close();
      if (window.RadastraReader) {
        window.RadastraReader.close();
        if (window.RadastraReader.isOpen()) return; // modification en cours : la question est posée (E43)
      }
      panel().replaceChildren();
      refresh(true); // Claude a pu réécrire son fichier : l'état est relu à chaque ouverture
    }
    panel().hidden = !value;
    toggle().setAttribute("aria-expanded", String(value));
  }

  function close() {
    if (!panel().hidden) open(false);
  }

  function init(received, session) {
    texts = received || {};
    if (!session) return; // page de démonstration : rien à brancher
    toggle().textContent = texts.connect;
    toggle().addEventListener("click", function () { open(panel().hidden); });
    var button = document.getElementById("connect-open");
    button.textContent = texts.connect;
    button.hidden = false;
    button.addEventListener("click", function () { open(true); });
    document.getElementById("settings-toggle").addEventListener("click", close);
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !panel().hidden) open(false);
    });
    refresh(false);
  }

  return { init: init, close: close };
})();
