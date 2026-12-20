// Language choice for the handbook. English pages live at the site root, the Polish and Russian ones in pl/ and ru/.
// An English page sends the reader to the saved language, or on a first visit to the browser's language.
// A page under pl/ or ru/ is never redirected: its address already names the language.
(function () {
  var LANGS = ["en", "pl", "ru"];
  var KEY = "regops-handbook-lang";
  var root = new URL(".", document.currentScript.src);
  var current = document.documentElement.lang || "en";

  function saved() {
    try {
      var value = localStorage.getItem(KEY);
      return LANGS.indexOf(value) >= 0 ? value : null;
    } catch (e) {
      return null;
    }
  }

  function fromBrowser() {
    var wanted = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || "en"];
    for (var i = 0; i < wanted.length; i++) {
      var code = String(wanted[i]).toLowerCase().split("-")[0];
      if (LANGS.indexOf(code) >= 0) return code;
    }
    return "en";
  }

  if (current === "en" && location.pathname.indexOf(root.pathname) === 0) {
    var target = saved() || fromBrowser();
    if (target !== "en") {
      var page = location.pathname.slice(root.pathname.length);
      location.replace(root.pathname + target + "/" + page + location.search + location.hash);
      return;
    }
  }

  document.addEventListener("click", function (event) {
    var link = event.target.closest ? event.target.closest(".lang a[hreflang]") : null;
    if (!link) return;
    try {
      localStorage.setItem(KEY, link.getAttribute("hreflang"));
    } catch (e) {
      /* private mode: the link still works, the choice is just not remembered */
    }
  });
})();
