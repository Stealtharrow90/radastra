// Dates et heures affichées par la fenêtre (E44, E45), au même format partout :
// fiche au survol, lecture d'une note, « À valider », « Lu par Claude ».
//
// Un modèle est un texte avec des morceaux entre accolades : {dd}.{MM}.{yyyy},
// {h}:{mm} {tt}… « Automatique » prend le format régional que Python a lu dans
// Windows (graph.formats), sinon celui de la langue de l'interface (texts.date,
// texts.time). Le choix est gardé dans la fenêtre, jamais dans le coffre.
window.RadastraDates = (function () {
  "use strict";

  var DATE_CHOICES = ["auto", "dmy-dot", "dmy-slash", "mdy-slash", "iso"];
  var DATE_MODELS = {
    "dmy-dot": "{dd}.{MM}.{yyyy}",
    "dmy-slash": "{dd}/{MM}/{yyyy}",
    "mdy-slash": "{MM}/{dd}/{yyyy}",
    "iso": "{yyyy}-{MM}-{dd}",
  };
  var TIME_CHOICES = ["auto", "24", "12"];
  var TIME_MODELS = { "24": "{HH}:{mm}", "12": "{h}:{mm} {tt}" };

  var regional = {};
  var texts = {};
  var choice = { date: "auto", time: "auto" };

  function readChoice(key, allowed) {
    var value = null;
    try { value = window.localStorage.getItem("radastra." + key); } catch (error) { /* stockage refusé */ }
    return allowed.indexOf(value) >= 0 ? value : "auto";
  }

  function init(formats, received) {
    regional = formats || {};
    texts = received || {};
    choice.date = readChoice("dateFormat", DATE_CHOICES);
    choice.time = readChoice("timeFormat", TIME_CHOICES);
  }

  function setChoice(kind, value) {
    var allowed = kind === "date" ? DATE_CHOICES : TIME_CHOICES;
    choice[kind] = allowed.indexOf(value) >= 0 ? value : "auto";
    try {
      window.localStorage.setItem("radastra." + (kind === "date" ? "dateFormat" : "timeFormat"), choice[kind]);
    } catch (error) { /* stockage refusé : le choix vaut pour cette fois */ }
  }

  function dateModel(which) {
    which = which || choice.date;
    return DATE_MODELS[which] || regional.date || texts.date || DATE_MODELS.iso;
  }

  function timeModel(which) {
    which = which || choice.time;
    return TIME_MODELS[which] || regional.time || texts.time || TIME_MODELS["24"];
  }

  function two(n) { return (n < 10 ? "0" : "") + n; }

  // Remplit le modèle ; un morceau inconnu reste tel quel plutôt que de disparaître.
  function fill(model, year, month, day, hour, minute, second) {
    var h12 = hour % 12 || 12;
    var parts = {
      yyyy: String(year), yy: two(year % 100), MM: two(month), M: String(month), dd: two(day), d: String(day),
      HH: two(hour), H: String(hour), hh: two(h12), h: String(h12), mm: two(minute), ss: two(second),
      tt: hour < 12 ? (regional.am || "AM") : (regional.pm || "PM"),
    };
    return model.replace(/\{(\w+)\}/g, function (all, key) { return key in parts ? parts[key] : all; });
  }

  var ISO = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?/;

  function parse(value) {
    var found = ISO.exec(String(value || ""));
    if (!found) return null;
    return found.slice(1).map(function (part) { return part === undefined ? null : Number(part); });
  }

  // « 2026-12-13 » ou « 2026-12-13T17:45:00+01:00 » → date au format choisi ;
  // une valeur illisible est rendue telle quelle (E44).
  function formatDate(value, which) {
    var p = parse(value);
    if (!p) return String(value || "");
    return fill(dateModel(which), p[0], p[1], p[2], 0, 0, 0);
  }

  // Heure telle qu'écrite dans la valeur (heure locale du serveur), sans conversion de fuseau.
  function formatTime(value, which) {
    var p = parse(value);
    if (!p || p[3] === null) return "";
    return fill(timeModel(which), 2000, 1, 1, p[3], p[4], p[5] || 0);
  }

  function formatDateTime(value) {
    var time = formatTime(value);
    var day = formatDate(value);
    return parse(value) ? (time ? day + " " + time : day) : "";
  }

  // Exemple pour la liste des réglages : aujourd'hui, à l'heure qu'il est.
  function example(kind, which) {
    var now = new Date();
    var iso = now.getFullYear() + "-" + two(now.getMonth() + 1) + "-" + two(now.getDate()) +
      "T" + two(now.getHours()) + ":" + two(now.getMinutes());
    return kind === "date" ? formatDate(iso, which) : formatTime(iso, which);
  }

  return {
    DATE_CHOICES: DATE_CHOICES, TIME_CHOICES: TIME_CHOICES,
    init: init, setChoice: setChoice, choice: function (kind) { return choice[kind]; },
    formatDate: formatDate, formatTime: formatTime, formatDateTime: formatDateTime, example: example,
  };
})();
