// Écran « À valider » (section 22, E36 ; section 25, V1 à V8) : les propositions
// de Claude, déposées dans la boîte à valider.
//
// Règle de sécurité (E7) : ces textes viennent d'Internet (une conversation
// claude.ai). Ils sont toujours posés comme du texte (textContent), jamais
// comme du HTML. Rien n'entre dans le coffre sans un clic de la personne :
// « Garder » en fait une note du domaine choisi (Python vérifie tout),
// « Refuser » la range à part dans la boîte, sans la supprimer.
"use strict";

window.RadastraInbox = (function () {
  var texts = {};
  var CONFIRM_MS = 6000; // le second clic de « Refuser » doit venir dans ce délai
  var notice = null; // message après « Garder » ou « Refuser », montré en haut de la liste
  var changed = 0; // notes gardées depuis le dernier affichage de la galaxie
  var RELOAD_KEY = "radastra-inbox-reload"; // rouvre ce panneau après « Actualiser la galaxie »
  var reloaded = false;

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text; // E7 : du texte, jamais du HTML
    return node;
  }

  function panel() { return document.getElementById("inbox"); }
  function toggle() { return document.getElementById("inbox-toggle"); }

  function setCount(count) {
    toggle().textContent = texts.inbox + " (" + count + ")";
  }

  // Date et heure lisibles tirées de proposed_at (ISO), au format choisi dans
  // les réglages (E44, E45), par exemple « 04.12.2026 10:15 » ; sinon rien.
  function shortDate(value) {
    return window.RadastraDates ? window.RadastraDates.formatDateTime(value) : "";
  }

  function meta(item) {
    return [shortDate(item.proposed_at), item.change ? texts.inbox_change : "", item.domain].filter(Boolean).join(" · ");
  }

  function showList(data) {
    var box = panel();
    box.replaceChildren();
    box.appendChild(el("h2", "", texts.inbox));
    box.appendChild(el("p", "hint", texts.inbox_hint));
    if (notice) box.appendChild(el("p", "notice" + (notice.error ? " error" : ""), notice.text));
    if (changed) {
      var reload = el("button", "reload", texts.inbox_refresh);
      reload.type = "button";
      reload.addEventListener("click", function () {
        try { window.sessionStorage.setItem(RELOAD_KEY, "1"); } catch (error) { /* stockage refusé */ }
        window.location.reload();
      });
      box.appendChild(reload);
    }
    if (data.unavailable) {
      box.appendChild(el("p", "empty", texts.inbox_unavailable));
      return;
    }
    // Démo : pas de boîte réelle, donc pas de collage (C12, comme V8).
    // Démo : ni import ni collage (I1).
    if (data.domains && data.import_prompt) box.appendChild(importButton(data));
    if (data.domains) box.appendChild(pasteButton(data));
    if (data.write_rules) box.appendChild(rulesButton(data)); // absent de la démo et de l'exemple (R1)
    if (!data.items.length) {
      box.appendChild(el("p", "empty", texts.inbox_empty));
      return;
    }
    var list = el("ul");
    data.items.forEach(function (item) {
      var row = el("li");
      var button = el("button", "proposal");
      button.type = "button";
      button.appendChild(el("span", "title", item.title));
      var line = meta(item);
      if (line) button.appendChild(el("span", "meta", line));
      if (item.summary) button.appendChild(el("span", "summary", item.summary));
      button.addEventListener("click", function () { showItem(item, data); });
      row.appendChild(button);
      list.appendChild(row);
    });
    box.appendChild(list);
    if (data.more) box.appendChild(el("p", "hint", texts.inbox_more + " " + data.more));
  }

  // --- Coller une réponse de Claude (section 26, C1 à C12) ---------------------------------
  // Le texte collé part tel quel à Python, qui lit les blocs et dépose des propositions
  // dans la boîte : rien n'entre dans le coffre sans « Garder ».

  function pasteButton(data) {
    var button = el("button", "paste-open", texts.inbox_paste);
    button.type = "button";
    button.addEventListener("click", function () { showPaste(data); });
    return button;
  }

  function count(key, value) { return texts[key].replace("{count}", value); }

  // Une ligne par bloc refusé : « – bloc 2 (« Four ») : Titre refusé… »
  function refusedList(refused) {
    return refused.map(function (item) {
      var name = item.title
        ? texts.inbox_paste_block_titled.replace("{number}", item.block).replace("{title}", item.title)
        : texts.inbox_paste_block.replace("{number}", item.block);
      return "\n– " + name + " : " + item.message;
    }).join("");
  }

  // Compte rendu après le dépôt (C9), montré en haut de la liste : une information par ligne.
  function report(result) {
    var parts = [count("inbox_paste_added", result.added || 0)];
    if (result.skipped) parts.push(count("inbox_paste_skipped", result.skipped));
    if (result.sensitive) parts.push(count("inbox_paste_sensitive", result.sensitive));
    if (result.refused && result.refused.length) {
      parts.push(texts.inbox_paste_refused.replace("{list}", refusedList(result.refused)));
    }
    if (result.status === "failed") parts.push(texts.inbox_paste_failed);
    var failed = result.status === "failed" || (!result.added && result.refused && result.refused.length);
    return { text: parts.join("\n"), error: !!failed };
  }

  function showPaste(data) {
    editing = null;
    var box = panel();
    box.replaceChildren();
    var back = el("button", "back", texts.inbox_back);
    back.type = "button";
    back.addEventListener("click", function () { showList(data); });
    box.appendChild(back);
    box.appendChild(el("h3", "", texts.inbox_paste));
    box.appendChild(el("p", "hint", texts.inbox_paste_hint));
    var label = el("label", "edit-label", texts.inbox_paste_label);
    var area = el("textarea", "edit-body paste-text");
    area.spellcheck = false;
    label.appendChild(area);
    box.appendChild(label);
    var add = el("button", "keep", texts.inbox_paste_add);
    add.type = "button";
    add.disabled = true;
    area.addEventListener("input", function () { add.disabled = !area.value.trim(); });
    var bar = el("div", "actions"); // même présentation que les boutons d'une proposition
    var row = el("div", "buttons");
    row.appendChild(add);
    bar.appendChild(row);
    var message = el("p", "notice error");
    message.hidden = true;
    bar.appendChild(message);
    box.appendChild(bar);

    function stay(text) { // refus sans dépôt : le texte reste là pour être corrigé
      add.disabled = false;
      area.disabled = false;
      message.textContent = text;
      message.hidden = false;
    }

    add.addEventListener("click", function () {
      add.disabled = area.disabled = true;
      message.hidden = true;
      window.RadastraBridge.pasteProposals(area.value).then(function (result) {
        var status = result && result.status;
        if (status === "none") stay(texts.inbox_paste_none);
        else if (status === "too_long") stay(texts.inbox_paste_too_long);
        else if (status === "too_many") {
          stay(texts.inbox_paste_too_many.replace("{count}", result.count).replace("{free}", result.free));
        } else if (status === "done" || status === "failed") {
          notice = report(result);
          refresh(); // la liste relue montre les nouvelles propositions (C9)
        } else stay(texts.inbox_paste_failed);
      }, function () { stay(texts.inbox_paste_failed); });
    });
    area.focus();
  }

  // --- Importer ce que Claude sait de moi (section 27, I1 à I6) ----------------------------
  // Python a préparé le message (I2, I3) ; la page le montre et le copie, rien n'est envoyé.

  function importButton(data) {
    var button = el("button", "paste-open", texts.inbox_import);
    button.type = "button";
    button.addEventListener("click", function () { showImport(data); });
    return button;
  }

  // Copie dans le presse-papiers (I5) ; sinon, le texte est sélectionné pour un Ctrl+C.
  function copyText(area, done, failed) {
    function fallback() {
      area.focus();
      area.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (error) { ok = false; }
      if (ok) done(); else failed();
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(area.value).then(done, fallback);
    } else fallback();
  }

  function showImport(data) {
    editing = null;
    var box = panel();
    box.replaceChildren();
    var back = el("button", "back", texts.inbox_back);
    back.type = "button";
    back.addEventListener("click", function () { showList(data); });
    box.appendChild(back);
    box.appendChild(el("h3", "", texts.inbox_import));
    ["inbox_import_step1", "inbox_import_step2", "inbox_import_step3"].forEach(function (key) {
      box.appendChild(el("p", "step", texts[key]));
    });
    box.appendChild(el("p", "hint", texts.inbox_import_plans));
    box.appendChild(el("p", "hint", texts.inbox_import_cost));
    var label = el("label", "edit-label", texts.inbox_import_label);
    var area = el("textarea", "edit-body import-text");
    area.readOnly = true;
    area.spellcheck = false;
    area.value = data.import_prompt;
    label.appendChild(area);
    box.appendChild(label);
    var bar = el("div", "actions");
    var row = el("div", "buttons");
    var copy = el("button", "keep", texts.inbox_import_copy);
    copy.type = "button";
    var paste = el("button", "", texts.inbox_import_paste);
    paste.type = "button";
    paste.addEventListener("click", function () { showPaste(data); });
    row.appendChild(copy);
    row.appendChild(paste);
    bar.appendChild(row);
    var message = el("p", "notice");
    message.hidden = true;
    bar.appendChild(message);
    box.appendChild(bar);
    copy.addEventListener("click", function () {
      copyText(area, function () {
        message.className = "notice";
        message.textContent = texts.inbox_import_copied;
        message.hidden = false;
      }, function () {
        message.className = "notice error";
        message.textContent = texts.inbox_import_copy_failed;
        message.hidden = false;
      });
    });
  }

  // --- Règles d'écriture pour Claude Code (section 29, R1 à R6) ------------------------------
  // Python a préparé les deux versions ; la page les montre et les copie, sans rien écrire.

  function rulesButton(data) {
    var button = el("button", "paste-open", texts.inbox_rules);
    button.type = "button";
    button.addEventListener("click", function () { showRules(data); });
    return button;
  }

  function showRules(data) {
    editing = null;
    var rules = data.write_rules;
    var box = panel();
    box.replaceChildren();
    var back = el("button", "back", texts.inbox_back);
    back.type = "button";
    back.addEventListener("click", function () { showList(data); });
    box.appendChild(back);
    box.appendChild(el("h3", "", texts.inbox_rules));
    box.appendChild(el("p", "hint", texts.inbox_rules_intro));
    ["inbox_rules_step1", "inbox_rules_step2", "inbox_rules_step3"].forEach(function (key) {
      box.appendChild(el("p", "step", texts[key]));
    });
    var area = el("textarea", "edit-body import-text");
    area.readOnly = true;
    area.spellcheck = false;
    var message = el("p", "notice");
    message.hidden = true;
    var choices = el("div", "rules-choice");
    choices.setAttribute("role", "radiogroup");
    choices.setAttribute("aria-label", texts.inbox_rules);
    ["ask", "direct"].forEach(function (mode) {
      var label = el("label", "");
      var radio = el("input", "");
      radio.type = "radio";
      radio.name = "rules-mode";
      radio.value = mode;
      radio.checked = mode === "ask"; // R2 : la version prudente d'abord
      radio.disabled = !rules[mode]; // R3 : écriture directe seulement avec Git
      radio.addEventListener("change", function () {
        area.value = rules[mode];
        message.hidden = true; // « Règles copiées » parlait de l'autre version
      });
      label.appendChild(radio);
      label.appendChild(el("span", "", texts["inbox_rules_" + mode]));
      choices.appendChild(label);
    });
    box.appendChild(choices);
    if (!rules.direct) box.appendChild(el("p", "hint", texts.inbox_rules_no_git));
    area.value = rules.ask;
    var label = el("label", "edit-label", texts.inbox_rules_label);
    label.appendChild(area);
    box.appendChild(label);
    box.appendChild(el("p", "hint", texts.inbox_rules_limit));
    var bar = el("div", "actions");
    var row = el("div", "buttons");
    var copy = el("button", "keep", texts.inbox_rules_copy);
    copy.type = "button";
    row.appendChild(copy);
    bar.appendChild(row);
    bar.appendChild(message);
    box.appendChild(bar);
    copy.addEventListener("click", function () {
      copyText(area, function () {
        message.className = "notice";
        message.textContent = texts.inbox_rules_copied;
        message.hidden = false;
      }, function () {
        message.className = "notice error";
        message.textContent = texts.inbox_rules_copy_failed;
        message.hidden = false;
      });
    });
    back.focus();
  }

  // Correction en cours (V9) : { item, title, body } (les deux zones de saisie), sinon null.
  var editing = null;

  // Vrai si la correction en cours a changé le titre ou le texte.
  function dirty() {
    return editing !== null && (editing.title.value !== editing.item.title || editing.body.value !== editing.item.body);
  }

  // Avant de quitter une correction modifiée : une question dans le panneau (comme E43) ;
  // « Abandonner » lance `then`, « Continuer la correction » revient à la saisie.
  function leave(then) {
    if (!dirty()) { editing = null; then(); return; }
    var box = panel();
    var old = box.querySelector(".inbox-confirm");
    if (old) old.remove();
    var ask = el("div", "inbox-confirm");
    ask.appendChild(el("p", "", texts.inbox_discard));
    var yes = el("button", "discard", texts.inbox_discard_yes);
    var no = el("button", "", texts.inbox_discard_no);
    yes.type = no.type = "button";
    yes.addEventListener("click", function () { editing = null; then(); });
    no.addEventListener("click", function () { ask.remove(); if (editing) editing.body.focus(); });
    ask.appendChild(yes);
    ask.appendChild(no);
    box.insertBefore(ask, box.firstChild);
    box.scrollTop = 0;
    no.focus();
  }

  // « un mot de passe (texte, ligne 4), une clé d'API (titre) » : jamais le secret lui-même (V11).
  function sensitiveList(found) {
    return found.map(function (hit) {
      var where = hit.field === "body"
        ? texts.sensitive_in_body.replace("{line}", hit.line)
        : texts["sensitive_in_" + hit.field] || hit.field;
      return (texts["sensitive_" + hit.kind] || hit.kind) + " (" + where + ")";
    }).join(", ");
  }

  // Caractères invisibles ou qui inversent l'écriture : montrés « [U+202E] », pour ne valider
  // que ce qu'on voit (V13). Ceux qui composent un émoji restent tels quels.
  function reveal(text) {
    return text.replace(/[\p{Cc}\p{Cf}\p{Co}\p{Zl}\p{Zp}\p{Default_Ignorable_Code_Point}]/gu, function (char, at) {
      if (char === "\n" || char === "\t") return char;
      var before = text.slice(Math.max(0, at - 2), at);
      if (char === "\uFE0F" && /[\p{Emoji}]$/u.test(before)) return char;
      if (char === "\u200D" && /[\p{Extended_Pictographic}\p{Emoji_Modifier}\uFE0F]$/u.test(before) &&
          /^\p{Extended_Pictographic}/u.test(text.slice(at + 1, at + 3))) return char;
      return "[U+" + char.codePointAt(0).toString(16).toUpperCase().padStart(4, "0") + "]";
    });
  }

  function hides(item) {
    var parts = item.change ? item.change.rows.map(function (row) { return row.text; }).concat(item.change.new_summary) : [item.body];
    return parts.some(function (text) { return reveal(text) !== text; });
  }

  function showItem(item, data) {
    editing = null;
    var box = panel();
    box.replaceChildren();
    var back = el("button", "back", texts.inbox_back);
    back.type = "button";
    back.addEventListener("click", function () { leave(function () { showList(data); }); });
    box.appendChild(back);
    var heading = el("h3", "", item.title);
    box.appendChild(heading);
    var line = [meta(item)].concat(item.tags.length ? ["#" + item.tags.join(" #")] : []).filter(Boolean).join(" · ");
    if (line) box.appendChild(el("p", "meta", line));
    if (item.summary) box.appendChild(el("p", "summary", item.summary));
    var found = item.sensitive || [];
    if (found.length) {
      var warn = el("p", "notice warn", texts.inbox_sensitive.replace("{list}", sensitiveList(found)));
      warn.setAttribute("role", "status");
      box.appendChild(warn);
    }
    if (hides(item)) box.appendChild(el("p", "notice warn", texts.inbox_hidden));
    if (item.change) {
      box.appendChild(changeView(item.change));
      if (data.domains) box.appendChild(actions(item, data, { heading: heading, view: null }));
      back.focus();
      return;
    }
    var view = el("pre", "body", item.too_big ? texts.inbox_too_big : reveal(item.body));
    box.appendChild(view);
    // Démo : pas de boîte réelle, donc ni domaines ni boutons (la liste suffit).
    if (data.domains && !item.too_big) box.appendChild(actions(item, data, { heading: heading, view: view }));
    back.focus();
  }

  // Modification proposée (section 32) : lignes retirées, lignes ajoutées, un peu de contexte.
  // Le signe et le texte lu à l'écran disent la même chose que la couleur.
  function changeView(change) {
    var box = el("div", "change");
    box.appendChild(el("p", "meta path", change.path)); // deux notes peuvent porter le même nom
    if (change.status !== "ready") box.appendChild(el("p", "notice error", texts["inbox_err_" + (change.status === "stale" ? "stale" : "note_missing")]));
    function row(kind, text) {
      var line = el("div", "line " + kind);
      var sign = el("span", "sign", kind === "old" ? "−" : kind === "new" ? "+" : " ");
      if (kind !== "same") sign.setAttribute("aria-label", texts["inbox_change_" + kind]);
      line.appendChild(sign);
      line.appendChild(el("span", "text", reveal(text)));
      return line;
    }
    if (change.new_summary) {
      box.appendChild(el("p", "edit-label", texts.inbox_change_summary));
      var summary = el("div", "diff");
      summary.appendChild(row("old", change.old_summary));
      summary.appendChild(row("new", change.new_summary));
      box.appendChild(summary);
    }
    if (change.rows.length) {
      box.appendChild(el("p", "edit-label", texts.inbox_change_text));
      var diff = el("div", "diff");
      change.rows.forEach(function (item) { diff.appendChild(row(item.kind, item.text)); });
      box.appendChild(diff);
    }
    return box;
  }

  // Domaine où garder la note : ceux du coffre, plus celui que propose Claude s'il est nouveau (V2).
  function domainPicker(item, data) {
    var select = el("select", "domain");
    select.setAttribute("aria-label", texts.inbox_domain);
    var choices = data.domains.slice();
    if (!item.domain) {
      var pick = el("option", "", texts.inbox_domain_pick);
      pick.value = "";
      select.appendChild(pick);
    } else if (choices.indexOf(item.domain) < 0) {
      var fresh = el("option", "", texts.inbox_domain_new.replace("{domain}", item.domain));
      fresh.value = item.domain;
      select.appendChild(fresh);
    }
    choices.forEach(function (name) {
      var option = el("option", "", name);
      option.value = name;
      select.appendChild(option);
    });
    select.value = item.domain || "";
    return select;
  }

  function actions(item, data, shown) {
    var bar = el("div", "actions");
    var label = el("label", "domain-row");
    label.appendChild(el("span", "", texts.inbox_domain));
    var select = domainPicker(item, data);
    label.appendChild(select);
    bar.appendChild(label);
    var row = el("div", "buttons");
    var fix = el("button", "fix", texts.inbox_edit);
    var refuse = el("button", "refuse", texts.inbox_refuse);
    var keep = el("button", "keep", item.change ? texts.inbox_change_apply : texts.inbox_keep);
    // Une modification garde sa note et son domaine ; elle s'applique telle quelle ou pas du tout.
    label.hidden = fix.hidden = !!item.change;
    function ready() { return item.change ? item.change.status === "ready" : !!select.value; }
    fix.type = refuse.type = keep.type = "button";
    keep.disabled = !ready();
    select.addEventListener("change", function () { keep.disabled = !ready(); });
    var armed = null;
    refuse.addEventListener("click", function () {
      if (armed === null) { // premier clic : on demande de confirmer
        refuse.textContent = texts.inbox_refuse_confirm;
        refuse.classList.add("armed");
        armed = window.setTimeout(function () {
          armed = null;
          refuse.textContent = texts.inbox_refuse;
          refuse.classList.remove("armed");
        }, CONFIRM_MS);
        return;
      }
      window.clearTimeout(armed);
      armed = null;
      busy(true);
      window.RadastraBridge.refuseProposal(item.file).then(function (result) {
        if (result && result.status === "moved") {
          editing = null; // refusée : la correction en cours n'a plus d'objet
          done({ text: texts.inbox_refused.replace("{title}", item.title).replace("{folder}", result.folder) });
        } else {
          fail(result);
        }
      }, function () { fail(null); });
    });
    fix.addEventListener("click", startEditing);
    keep.addEventListener("click", function () { send(false, false); });
    row.appendChild(fix);
    row.appendChild(refuse);
    row.appendChild(keep);
    bar.appendChild(row);
    var message = el("p", "notice error");
    message.hidden = true;
    bar.appendChild(message);

    // Corriger (V9) : le titre et le texte deviennent modifiables ; rien n'est écrit
    // avant « Garder », la proposition reste intacte dans la boîte.
    function startEditing() {
      if (editing) { editing.body.focus(); return; }
      var titleLabel = el("label", "edit-label", texts.inbox_edit_title);
      var title = el("input", "edit-title");
      title.type = "text";
      title.value = item.title; // une propriété, jamais du HTML (E7)
      title.spellcheck = true;
      titleLabel.appendChild(title);
      var bodyLabel = el("label", "edit-label", texts.inbox_edit_body);
      var body = el("textarea", "edit-body");
      body.value = item.body;
      body.spellcheck = true;
      bodyLabel.appendChild(body);
      var tools = el("div", "edit-tools");
      tools.appendChild(el("p", "hint", texts.inbox_edit_hint));
      var cancel = el("button", "", texts.inbox_edit_cancel);
      cancel.type = "button";
      cancel.addEventListener("click", function () {
        leave(function () { showItem(item, data); });
      });
      tools.appendChild(cancel);
      var form = el("div", "edit");
      form.appendChild(titleLabel);
      form.appendChild(bodyLabel);
      form.appendChild(tools);
      shown.heading.hidden = true;
      shown.view.replaceWith(form);
      fix.hidden = true;
      editing = { item: item, title: title, body: body };
      body.focus();
    }

    function busy(value) {
      keep.disabled = value || !ready();
      refuse.disabled = select.disabled = fix.disabled = value;
    }

    function fail(result) {
      busy(false);
      message.className = "notice error";
      var reason = (result && result.reason) || "failed";
      message.textContent = (result && result.message) || texts["inbox_err_" + reason] || texts.inbox_err_failed;
      message.hidden = false;
    }

    function done(value) {
      notice = value;
      refresh();
    }

    // La note a changé sous les yeux de la personne : on lui remontre l'avant et l'après du moment.
    function again(text) {
      window.RadastraBridge.getInbox().then(function (fresh) {
        var next = fresh.items.filter(function (other) { return other.file === item.file; })[0];
        if (!next) { done({ text: text, error: true }); return; }
        showItem(next, fresh);
        panel().insertBefore(el("p", "notice warn", text), panel().firstChild);
      }, function () { fail(null); });
    }

    // Une question sous les boutons, avec ses deux choix côte à côte.
    function ask(text, noLabel, onNo, yesLabel, onYes) {
      busy(false);
      message.replaceChildren();
      message.className = "notice warn";
      message.appendChild(el("span", "", text + " "));
      var no = el("button", "", noLabel);
      var yes = el("button", "keep", yesLabel);
      no.type = yes.type = "button";
      no.addEventListener("click", function () { message.hidden = true; onNo(); });
      yes.addEventListener("click", function () { message.hidden = true; onYes(); });
      var choices = el("span", "choices"); // les deux boutons restent ensemble, sans passer à la ligne
      choices.appendChild(no);
      choices.appendChild(yes);
      message.appendChild(choices);
      message.hidden = false;
      yes.focus();
    }

    // `confirmed` : la personne a déjà répondu « Garder quand même » à l'alerte (V12).
    function send(newDomain, confirmed) {
      var domain = select.value;
      if (!ready()) return;
      busy(true);
      message.hidden = true;
      var correction = dirty() ? { title: editing.title.value, body: editing.body.value, version: item.version }
        : { version: item.version, note: item.change ? item.change.version : "" }; // ce qui a été montré, rien d'autre
      window.RadastraBridge.keepProposal(item.file, domain, newDomain, correction, confirmed).then(function (result) {
        var status = result && result.status;
        if (status === "refused" && (result.reason === "note_changed" || (item.change && result.reason === "changed"))) {
          again(texts["inbox_err_" + result.reason]);
        } else if (status === "kept") {
          editing = null;
          changed += 1;
          var title = correction.title ? result.path.split("/").pop().replace(/\.md$/, "") : item.title;
          var text = result.changed ? texts.inbox_change_done.replace("{title}", title)
            : texts.inbox_kept.replace("{title}", title).replace("{domain}", domain);
          done({ text: result.log ? text : text + " " + texts.inbox_kept_nolog });
        } else if (status === "sensitive") {
          ask(texts.inbox_sensitive_keep.replace("{list}", sensitiveList(result.found || [])),
            item.change ? texts.inbox_cancel : texts.inbox_sensitive_fix, item.change ? function () {} : startEditing,
            texts.inbox_sensitive_yes, function () { send(newDomain, true); });
        } else if (status === "new_domain") {
          // Domaine encore absent du coffre : on demande avant de le créer (V2).
          ask(texts.inbox_new_domain.replace("{domain}", result.domain),
            texts.inbox_cancel, function () {},
            texts.inbox_new_domain_yes, function () { send(true, confirmed); });
        } else {
          fail(result);
        }
      }, function () { fail(null); });
    }

    return bar;
  }

  // Relu à chaque ouverture : une proposition déposée depuis le téléphone
  // apparaît sans relancer la fenêtre.
  function refresh() {
    return window.RadastraBridge.getInbox().then(function (data) {
      setCount(data.items.length + (data.more || 0));
      if (!panel().hidden) showList(data);
      return data;
    });
  }

  // Retour sur la fenêtre (clic, Alt+Tab, fenêtre restaurée) : relit seulement le
  // compteur, sans toucher au panneau, pour ne pas quitter la proposition ouverte.
  function recount() {
    if (document.hidden) return;
    window.RadastraBridge.getInbox().then(function (data) {
      setCount(data.items.length + (data.more || 0));
    }).catch(function () {});
  }

  function open(value) {
    if (!value && dirty()) { leave(function () { open(false); }); return; } // correction en cours (V9)
    if (!value) editing = null;
    if (value) {
      // Un seul panneau à la fois, à droite. Les autres sont fermés AVANT d'ouvrir
      // celui-ci : fermer les réglages ferme aussi ce panneau s'il est déjà ouvert.
      var settings = document.getElementById("settings");
      if (!settings.hidden) document.getElementById("settings-toggle").click();
      if (window.RadastraReads) window.RadastraReads.close();
      if (window.RadastraSearch) window.RadastraSearch.close();
      if (window.RadastraConnect) window.RadastraConnect.close();
      if (window.RadastraReader) window.RadastraReader.close();
    }
    panel().hidden = !value;
    toggle().setAttribute("aria-expanded", String(value));
    if (value) refresh();
  }

  function init(received) {
    texts = received || {};
    setCount(0);
    toggle().hidden = false;
    toggle().addEventListener("click", function () { open(panel().hidden); });
    document.getElementById("settings-toggle").addEventListener("click", function () {
      if (!panel().hidden) open(false);
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !panel().hidden) {
        open(false);
        if (panel().hidden) toggle().focus(); // sinon la question « Abandonner la correction ? » garde le focus
      }
    });
    window.addEventListener("focus", recount);
    document.addEventListener("visibilitychange", recount);
    refresh();
    // Retour après « Actualiser la galaxie » : le panneau se rouvre où on l'avait laissé.
    try {
      reloaded = window.sessionStorage.getItem(RELOAD_KEY) === "1";
      window.sessionStorage.removeItem(RELOAD_KEY);
    } catch (error) { /* stockage refusé */ }
    if (reloaded) open(true);
  }

  // Galaxie rechargée depuis ce panneau : pas d'ouverture en vol (V6).
  function quietReload() { return reloaded; }

  return { init: init, refresh: refresh, quietReload: quietReload };
})();
