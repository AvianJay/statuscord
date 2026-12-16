/* Persist only an explicit language choice. A shared ?lang= link is a one-page override. */
(function () {
  "use strict";
  var select = document.querySelector(".sc-language select");
  if (!select) return;
  select.addEventListener("change", function () {
    var lang = select.value;
    if (!["en", "zh-TW", "ja"].includes(lang)) return;
    try {
      document.cookie = "statuscord_lang=" + lang + "; Path=/; Max-Age=31536000; SameSite=Lax" +
        (location.protocol === "https:" ? "; Secure" : "");
    } catch (_) {
      // The query override still works without a cookie.
    }
    var url = new URL(location.href);
    url.searchParams.set("lang", lang);
    location.assign(url);
  });
})();
