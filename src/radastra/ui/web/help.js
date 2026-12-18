// Bulles « c'est quoi ? » (E48) : un petit « ? » à côté d'un mot de la fenêtre
// (domaine, lien, type…) ouvre une explication courte. Au survol, au passage
// du clavier (Tab) ou au clic (écran tactile) ; une seule bulle à la fois ;
// Échap ou un clic ailleurs la ferment. Le texte est mis comme texte, jamais
// comme HTML, et les lecteurs d'écran le lisent (aria-describedby).
window.RadastraHelp = (function () {
  "use strict";

  var texts = {};
  var counter = 0;
  var openButton = null;
  var pinned = false; // ouverte par un clic : reste ouverte quand la souris s'en va

  function bubbleOf(button) { return document.getElementById(button.getAttribute("aria-describedby")); }

  function hide() {
    if (openButton === null) return;
    var bubble = bubbleOf(openButton);
    if (bubble) bubble.hidden = true;
    openButton.setAttribute("aria-expanded", "false");
    openButton = null;
    pinned = false;
  }

  // Place la bulle sous le « ? », sans sortir de la fenêtre.
  function place(button, bubble) {
    var margin = 8;
    var box = button.getBoundingClientRect();
    var size = bubble.getBoundingClientRect();
    var left = Math.min(Math.max(margin, box.left + box.width / 2 - size.width / 2), window.innerWidth - size.width - margin);
    var top = box.bottom + 6;
    if (top + size.height > window.innerHeight - margin) top = Math.max(margin, box.top - size.height - 6);
    bubble.style.left = left + "px";
    bubble.style.top = top + "px";
  }

  function show(button) {
    if (openButton !== button) hide();
    sweep(); // ici, quand tout est dessiné : pendant un dessin, les nouveaux « ? » ne sont pas encore dans la page
    var bubble = bubbleOf(button);
    bubble.hidden = false;
    button.setAttribute("aria-expanded", "true");
    openButton = button;
    place(button, bubble);
  }

  // Retire les bulles dont le « ? » a disparu (légende ou panneau redessiné). Déclaration de fonction : utilisable plus haut.
  function sweep() {
    if (openButton !== null && !openButton.isConnected) { openButton = null; pinned = false; }
    Array.prototype.forEach.call(document.querySelectorAll(".whatis-bubble"), function (bubble) {
      if (!bubble.__button || !bubble.__button.isConnected) bubble.remove();
    });
  }

  // Ajoute un « ? » à la fin de `parent` pour le texte `help_<key>`. Rien si le texte manque.
  function attach(parent, key) {
    var text = texts["help_" + key];
    if (!parent || !text) return null;
    var id = "help-" + key + "-" + (++counter);
    var button = document.createElement("button");
    button.type = "button";
    button.className = "whatis";
    button.textContent = "?";
    button.setAttribute("aria-label", texts.help_what || "?");
    button.setAttribute("aria-describedby", id);
    button.setAttribute("aria-expanded", "false");
    var bubble = document.createElement("span");
    bubble.className = "whatis-bubble";
    bubble.id = id;
    bubble.setAttribute("role", "tooltip");
    bubble.textContent = text;
    bubble.hidden = true;
    bubble.__button = button;
    button.addEventListener("mouseenter", function () { if (!pinned) show(button); });
    button.addEventListener("mouseleave", function () { if (!pinned && openButton === button) hide(); });
    button.addEventListener("focus", function () { show(button); });
    button.addEventListener("blur", function () { if (openButton === button) hide(); });
    button.addEventListener("click", function (event) {
      // Le « ? » peut être dans un <label> ou un bouton : le clic ne coche rien et ne centre rien.
      event.preventDefault();
      event.stopPropagation();
      if (openButton === button && pinned) { hide(); return; }
      show(button);
      pinned = true;
    });
    parent.appendChild(button);
    document.body.appendChild(bubble); // hors des panneaux : jamais coupée par leur bord
    return button;
  }

  var listening = false;

  function init(received) {
    texts = received || {};
    if (listening) return; // la page peut être redessinée : les écouteurs, une seule fois
    listening = true;
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && openButton !== null) {
        event.stopPropagation(); // Échap ferme d'abord la bulle, pas le panneau
        hide();
      }
    }, true);
    document.addEventListener("click", function (event) {
      if (openButton !== null && event.target !== openButton) hide();
    });
    window.addEventListener("resize", hide);
  }

  return { init: init, attach: attach, hide: hide };
})();
