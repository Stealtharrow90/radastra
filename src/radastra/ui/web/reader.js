// Lecture d'une note (section 22, E41) : un clic sur une étoile ouvre, à droite,
// le texte complet de sa note. Le bouton « Modifier » (E43) remplace le texte
// par une zone de saisie : Python n'enregistre que si le fichier n'a pas changé
// depuis l'ouverture, et ne touche pas à l'en-tête (sauf la date).
//
// Règle de sécurité (E7) : le texte vient d'un fichier du coffre, peut-être
// importé : il est posé comme du texte (textContent, createTextNode), jamais
// comme du HTML. Les liens [[…]] deviennent des boutons seulement s'ils
// mènent à une étoile de la galaxie ; sinon ils restent du texte.
"use strict";

window.RadastraReader = (function () {
  var texts = {};
  var byName = Object.create(null); // nom de fichier ou titre, sans majuscules → identifiant
  var current = null; // identifiant de la note affichée
  var shown = null; // { node, data } : la note affichée et ce que Python en a dit
  var editor = null; // zone de saisie pendant une modification (E43), sinon null
  var original = ""; // texte au début de la modification : sert à savoir s'il a changé
  var request = 0; // seule la dernière demande compte (clics rapides)
  var LINK = /\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/g;

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text; // E7 : du texte, jamais du HTML
    return node;
  }

  function panel() { return document.getElementById("note"); }

  // [[Note]], [[Note#Titre]] ou [[Note|texte]] : la partie avant « # », « ^ » ou « | ».
  function linkTarget(name) {
    return byName[name.split("#")[0].split("^")[0].trim().toLowerCase()];
  }

  // Une ligne : texte simple, sauf les liens vers une étoile, qui deviennent des boutons.
  function inline(parent, line) {
    var last = 0, found;
    LINK.lastIndex = 0;
    while ((found = LINK.exec(line))) {
      if (found.index > last) parent.appendChild(document.createTextNode(line.slice(last, found.index)));
      var target = linkTarget(found[1]);
      var embedded = found.index > 0 && line[found.index - 1] === "!"; // ![[image]] : reste du texte
      if (target && !embedded) {
        var button = el("button", "wikilink", (found[2] || found[1]).trim());
        button.type = "button";
        button.__target = target;
        button.addEventListener("click", function (event) {
          if (window.RadastraGalaxy) window.RadastraGalaxy.focusPath(event.currentTarget.__target);
        });
        parent.appendChild(button);
      } else {
        parent.appendChild(document.createTextNode(found[0]));
      }
      last = LINK.lastIndex;
    }
    if (last < line.length) parent.appendChild(document.createTextNode(line.slice(last)));
  }

  // Mise en forme minimale : titres, lignes vides, blocs de code ; le reste tel quel.
  function showBody(box, body, title) {
    var article = el("div", "note-body");
    var code = false;
    var lines = body.split("\n");
    // Le titre est déjà en haut du panneau : un premier « # <titre> » identique est sauté (comme W17).
    var first = /^#[ \t]+(.*?)[ \t]*#*[ \t]*$/.exec((lines[0] || "").trim().replace(/’/g, "'"));
    if (first && first[1].toLowerCase() === String(title || "").replace(/’/g, "'").toLowerCase()) {
      lines.shift();
      while (lines.length && !lines[0].trim()) lines.shift();
    }
    lines.forEach(function (line) {
      if (/^\s*(```|~~~)/.test(line)) {
        code = !code;
        return;
      }
      var row;
      var heading = code ? null : /^(#{1,6})\s+(.*)$/.exec(line);
      if (code) row = el("div", "code", line);
      else if (heading) {
        row = el("div", "h h" + heading[1].length);
        inline(row, heading[2]);
      } else if (!line.trim()) row = el("div", "gap");
      else {
        row = el("div", "line");
        inline(row, line);
      }
      article.appendChild(row);
    });
    box.appendChild(article);
  }

  function show(node, data, status) {
    var box = panel();
    box.replaceChildren();
    editor = null;
    shown = { node: node, data: data };
    var head = el("div", "note-head");
    head.appendChild(el("h2", "", node.domain || texts.no_domain));
    if (data && data.found && data.editable) {
      var edit = el("button", "edit", texts.note_edit);
      edit.type = "button";
      edit.addEventListener("click", startEditing);
      head.appendChild(edit);
    }
    var button = el("button", "close", "×");
    button.type = "button";
    button.title = texts.note_close;
    button.setAttribute("aria-label", texts.note_close);
    button.addEventListener("click", close);
    head.appendChild(button);
    box.appendChild(head);
    box.appendChild(el("h3", "", node.title));
    var meta = [];
    if (node.updated) meta.push(texts.updated + " : " + formatDate(node.updated));
    if (node.author) meta.push(texts.author + " : " + node.author);
    if (meta.length) {
      var line = box.appendChild(el("p", "meta", meta.join(" · ")));
      if (node.author && window.RadastraHelp) window.RadastraHelp.attach(line, "author"); // E48
    }
    if (!data || !data.found) {
      box.appendChild(el("p", "empty", texts.note_missing));
      return;
    }
    if (status) box.appendChild(el("p", "hint saved", status));
    showBody(box, data.body, node.title);
    if (data.truncated) box.appendChild(el("p", "hint", texts.note_truncated));
  }

  // E43 : vrai s'il y a des modifications non enregistrées.
  function dirty() { return editor !== null && editor.value !== original; }

  // Avant de quitter une modification : si le texte a changé, une question dans le
  // panneau (pas la boîte système du navigateur, qui figerait toute la galaxie) ; « Abandonner »
  // lance `then`, « Continuer » revient à la saisie.
  function leave(then) {
    if (!dirty()) { then(); return; }
    var box = panel();
    var old = box.querySelector(".note-confirm");
    if (old) old.remove();
    var ask = el("div", "note-confirm");
    ask.appendChild(el("p", "", texts.note_discard));
    var yes = el("button", "discard", texts.note_discard_yes);
    yes.type = "button";
    var no = el("button", "keep", texts.note_discard_no);
    no.type = "button";
    ask.appendChild(yes);
    ask.appendChild(no);
    yes.addEventListener("click", function () { editor = null; then(); });
    no.addEventListener("click", function () { ask.remove(); if (editor) editor.focus(); });
    box.insertBefore(ask, editor);
    box.scrollTop = 0;
    no.focus();
  }

  // Date ISO (2026-12-13) écrite comme dans la langue choisie (13.12.2026 en français).
  function formatDate(value) {
    // Même format partout dans la fenêtre (E44) : voir dates.js.
    return window.RadastraDates ? window.RadastraDates.formatDate(value) : String(value || "");
  }

  function startEditing() {
    var box = panel();
    var data = shown.data;
    box.replaceChildren();
    var head = el("div", "note-head");
    head.appendChild(el("h2", "", shown.node.domain || texts.no_domain));
    box.appendChild(head);
    box.appendChild(el("h3", "", shown.node.title));
    var area = el("textarea", "note-editor");
    area.value = data.body; // une propriété, jamais du HTML (E7)
    area.spellcheck = true;
    area.setAttribute("aria-label", shown.node.title);
    var status = el("p", "hint", texts.note_shortcut);
    var save = el("button", "save", texts.note_save);
    save.type = "button";
    var cancel = el("button", "cancel", texts.note_cancel);
    cancel.type = "button";
    var actions = el("div", "note-actions");
    actions.appendChild(save);
    actions.appendChild(cancel);
    box.appendChild(area);
    box.appendChild(actions);
    box.appendChild(status);
    editor = area;
    original = data.body;
    save.addEventListener("click", function () { saveEditing(status, save); });
    cancel.addEventListener("click", cancelEditing);
    area.addEventListener("keydown", function (event) {
      if ((event.ctrlKey || event.metaKey) && (event.key === "s" || event.key === "S")) {
        event.preventDefault(); // pas la boîte « Enregistrer sous » du navigateur
        saveEditing(status, save);
      }
    });
    area.focus();
  }

  function cancelEditing() {
    leave(function () { show(shown.node, shown.data); });
  }

  function saveEditing(status, button) {
    if (button.disabled) return; // un seul enregistrement à la fois
    var node = shown.node, data = shown.data, body = editor.value, ticket = request;
    button.disabled = true;
    status.textContent = texts.note_saving;
    window.RadastraBridge.saveNote(data.path, body, data.version).then(function (result) {
      if (ticket !== request) return; // le panneau a changé de note entre-temps
      button.disabled = false;
      if (result && result.saved) {
        data.body = body.replace(/\r\n?/g, "\n").replace(/^\n+|\n+$/g, "");
        data.version = result.version;
        if (result.updated) node.updated = result.updated;
        show(node, data, texts.note_saved);
        return;
      }
      var reason = result && result.reason;
      status.textContent = reason === "changed" ? texts.note_changed
        : reason === "missing" ? texts.note_missing
        : reason === "refused" ? texts.note_refused : texts.note_failed;
    }).catch(function () {
      if (ticket !== request) return;
      button.disabled = false;
      status.textContent = texts.note_failed;
    });
  }

  // Un seul panneau à droite : la lecture ferme les réglages et les deux listes.
  function closeOthers() {
    if (!document.getElementById("settings").hidden) document.getElementById("settings-toggle").click();
    if (!document.getElementById("inbox").hidden) document.getElementById("inbox-toggle").click();
    if (window.RadastraReads) window.RadastraReads.close();
    if (window.RadastraSearch) window.RadastraSearch.close();
    if (window.RadastraConnect) window.RadastraConnect.close();
  }

  function open(node) {
    if (dirty()) { leave(function () { open(node); }); return; }
    closeOthers(); // d'abord : fermer les réglages ferme la lecture en cours (et change `request`)
    var ticket = ++request;
    current = node.id;
    var box = panel();
    box.hidden = false;
    box.replaceChildren(el("p", "hint", "…"));
    window.RadastraBridge.getNote(node.id).then(function (data) {
      if (ticket !== request) return; // une autre étoile a été cliquée entre-temps
      show(node, data);
      box.scrollTop = 0;
    }).catch(function () {
      if (ticket === request) show(node, null);
    });
  }

  function close() {
    if (dirty()) { leave(close); return; }
    request++;
    current = null;
    shown = null;
    editor = null;
    panel().hidden = true;
  }

  function init(received, nodes) {
    texts = received || {};
    // Comme Obsidian : un lien vise d'abord le nom du fichier, sinon le titre.
    (nodes || []).forEach(function (n) {
      var stem = n.id.split("/").pop().replace(/\.md$/i, "").toLowerCase();
      if (!(stem in byName)) byName[stem] = n.id;
    });
    (nodes || []).forEach(function (n) {
      var title = String(n.title || "").toLowerCase();
      if (title && !(title in byName)) byName[title] = n.id;
    });
    document.getElementById("settings-toggle").addEventListener("click", function () {
      if (current !== null) close();
    });
    document.addEventListener("keydown", function (event) {
      if (event.key !== "Escape" || current === null) return;
      if (editor !== null) cancelEditing(); // Échap pendant une modification : l'annule
      else close();
    });
  }

  function isOpen() { return current !== null; }

  return { init: init, open: open, close: close, isOpen: isOpen, formatDate: formatDate };
})();
