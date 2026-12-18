// Bandeau « Coffre d'exemple » et changement de coffre (section 23, K9 à K12).
//
// Sur le coffre d'exemple, un bandeau reste en haut : il dit que la personne est
// inventée, propose de remettre l'exemple à neuf (deux clics, pour ne rien perdre
// par erreur) et, si un vrai coffre est configuré, d'y revenir. Sur le vrai coffre,
// les Réglages proposent « Ouvrir le coffre d'exemple ». Après chaque changement,
// la page se recharge : tout est redessiné à partir du nouveau coffre.
window.RadastraSession = (function () {
  "use strict";

  var CONFIRM_MS = 6000; // le second clic de la remise à neuf doit venir dans ce délai
  var texts = {};

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text; // texte, jamais du HTML (E7)
    return node;
  }

  // Change de coffre, puis recharge la page. Une note en cours de modification
  // n'est jamais perdue en silence : la lecture demande d'abord (E43).
  function switchTo(call, button) {
    if (window.RadastraReader && window.RadastraReader.isOpen()) {
      window.RadastraReader.close();
      if (window.RadastraReader.isOpen()) return; // modification en cours : la question est posée
    }
    button.disabled = true;
    call().then(function (result) {
      if (result && result.ok) {
        window.location.reload();
        return;
      }
      button.disabled = false;
      button.textContent = texts.example_switch_failed;
    }, function () {
      button.disabled = false;
      button.textContent = texts.example_switch_failed;
    });
  }

  function button(text, className) {
    var node = el("button", className, text);
    node.type = "button";
    return node;
  }

  // --- Choisir son coffre (J1 à J8) ----------------------------------------------------------------

  // Petite fenêtre de question ou de message : un texte et des boutons, posée au centre.
  function ask(message, choices) {
    var box = document.getElementById("choose");
    box.replaceChildren();
    var text = el("p", "", message);
    text.id = "choose-text";
    box.appendChild(text);
    var bar = el("div", "bar");
    choices.forEach(function (choice, index) {
      var node = button(choice.label, index === choices.length - 1 ? "main" : "");
      node.addEventListener("click", function () {
        box.hidden = true;
        if (choice.run) choice.run();
      });
      bar.appendChild(node);
    });
    box.appendChild(bar);
    box.hidden = false;
    bar.lastChild.focus();
  }

  function answer(result, trigger) {
    var status = result && result.status;
    if (status === "done") {
      window.location.reload();
      return;
    }
    trigger.disabled = false;
    if (status === "cancelled") return;
    var ok = [{ label: texts.vault_ok }];
    var name = (result && result.name) || "";
    if (status === "empty" || status === "no_notes") {
      var keep = status === "empty";
      ask((keep ? texts.vault_empty : texts.vault_no_notes).replace("{name}", name), [
        { label: texts.vault_cancel },
        { label: keep ? texts.vault_empty_yes : texts.vault_no_notes_yes, run: function () {
          trigger.disabled = true;
          window.RadastraBridge.confirmVault(keep).then(function (next) { answer(next, trigger); },
            function () { answer({ status: "failed" }, trigger); });
        } },
      ]);
    } else if (status === "refused") {
      ask(texts["vault_refused_" + result.reason] || texts.vault_failed, ok);
    } else {
      ask(texts.vault_failed, ok);
    }
  }

  function choose(trigger) {
    if (window.RadastraReader && window.RadastraReader.isOpen()) {
      window.RadastraReader.close();
      if (window.RadastraReader.isOpen()) return; // modification en cours : la question est posée (E43)
    }
    trigger.disabled = true;
    window.RadastraBridge.chooseVault().then(function (result) { answer(result, trigger); },
      function () { answer({ status: "failed" }, trigger); });
  }

  // Après un changement de coffre : Claude ne lit la configuration qu'au démarrage (J8).
  function showChanged() {
    var banner = document.getElementById("session");
    banner.replaceChildren();
    banner.appendChild(el("span", "", texts.vault_changed));
    var close = button(texts.vault_ok, "back");
    close.addEventListener("click", function () { banner.hidden = true; });
    banner.appendChild(close);
    banner.hidden = false;
  }

  function showBanner(session) {
    var banner = document.getElementById("session");
    banner.replaceChildren();
    banner.appendChild(el("span", "", (texts.example_banner || "").replace("{person}", session.person)));
    var reset = button(texts.example_reset, "reset");
    var armed = null;
    reset.addEventListener("click", function () {
      if (armed === null) { // premier clic : on demande de confirmer
        reset.textContent = texts.example_reset_confirm;
        reset.classList.add("armed");
        armed = window.setTimeout(function () {
          armed = null;
          reset.textContent = texts.example_reset;
          reset.classList.remove("armed");
        }, CONFIRM_MS);
        return;
      }
      window.clearTimeout(armed);
      armed = null; // en cas d'échec, le prochain essai redemandera confirmation
      reset.classList.remove("armed");
      switchTo(window.RadastraBridge.resetExample, reset);
    });
    banner.appendChild(reset);
    var pick = button(texts.vault_choose, "back");
    pick.addEventListener("click", function () { choose(pick); });
    banner.appendChild(pick);
    if (session.has_real) {
      var back = button(texts.example_back, "back");
      back.addEventListener("click", function () { switchTo(window.RadastraBridge.openReal, back); });
      banner.appendChild(back);
    }
    banner.hidden = false;
    document.body.classList.add("example-vault");
  }

  function init(received, session) {
    texts = received || {};
    if (!session) return; // page de démonstration : ni bandeau ni bouton
    var open = document.getElementById("example-open");
    var change = document.getElementById("vault-choose");
    // Rubrique « Coffre » à part, sous un trait : on ne confond plus avec « Revoir la visite ».
    var section = document.getElementById("vault-section");
    if (section) {
      document.getElementById("vault-section-title").textContent = texts.vault_section;
      section.hidden = false;
    }
    if (change) {
      change.textContent = texts.vault_change;
      change.hidden = false;
      change.addEventListener("click", function () { choose(change); });
    }
    if (session.vault_changed) showChanged();
    if (session.example) {
      showBanner(session);
    } else if (session.can_open_example && open) {
      open.textContent = texts.example_open;
      open.hidden = false;
      open.addEventListener("click", function () { switchTo(window.RadastraBridge.openExample, open); });
    }
  }

  return { init: init };
})();
