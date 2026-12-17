/* Statuscord live updates (GPL-3.0-or-later).
 *
 * Configuration comes only from data attributes on [data-sc-live] roots:
 *   data-user-id       Discord user ID to subscribe to
 *   data-ws-url        WebSocket endpoint (Lanyard protocol, ?format=statuscord)
 *   data-fragment-url  same-origin URL returning the freshly rendered card fragment
 * Timers and progress bars are ticked every second from data-sc-* unix-millisecond attributes.
 */
(function () {
  "use strict";

  function clock(ms) {
    var s = Math.max(0, Math.floor(ms / 1000));
    var h = Math.floor(s / 3600);
    var m = Math.floor((s % 3600) / 60);
    var sec = s % 60;
    var mm = h ? String(m).padStart(2, "0") : String(m);
    return (h ? h + ":" : "") + mm + ":" + String(sec).padStart(2, "0");
  }

  function num(el, name) {
    var v = Number(el.getAttribute(name));
    return isFinite(v) && v > 0 ? v : null;
  }

  function tick(root) {
    var now = Date.now();
    root.querySelectorAll("[data-sc-elapsed]").forEach(function (el) {
      var start = num(el, "data-sc-elapsed");
      if (start) el.textContent = clock(now - start);
    });
    root.querySelectorAll("[data-sc-remaining]").forEach(function (el) {
      var end = num(el, "data-sc-remaining");
      if (end) el.textContent = clock(end - now);
    });
    root.querySelectorAll("[data-sc-position]").forEach(function (el) {
      var start = num(el, "data-sc-position");
      var end = num(el, "data-sc-end");
      if (start && end && end > start) el.textContent = clock(Math.min(Math.max(0, now - start), end - start));
    });
    root.querySelectorAll(".sc-progress[data-sc-start][data-sc-end]").forEach(function (el) {
      var start = num(el, "data-sc-start");
      var end = num(el, "data-sc-end");
      var fill = el.querySelector(".sc-progress-fill");
      if (start && end && end > start && fill) {
        var pct = Math.min(1, Math.max(0, (now - start) / (end - start)));
        fill.style.width = (pct * 100).toFixed(2) + "%";
      }
    });
  }

  function sameOrigin(url) {
    try {
      return new URL(url, window.location.href).origin === window.location.origin;
    } catch (e) {
      return false;
    }
  }

  function Live(root) {
    this.root = root;
    this.userId = root.getAttribute("data-user-id") || "";
    this.wsUrl = root.getAttribute("data-ws-url") || "";
    this.fragmentUrl = root.getAttribute("data-fragment-url") || "";
    this.attempt = 0;
    this.heartbeat = null;
    this.ws = null;
    this.connectedOnce = false;
    this.refreshTimer = null;
    this.fetching = false;
    this.pending = false;
    this.withdrawn = false;
  }

  Live.prototype.withdraw = function () {
    this.withdrawn = true;
    clearTimeout(this.refreshTimer);
    clearInterval(this.heartbeat);
    if (this.ws) this.ws.close();
    var message = document.createElement("div");
    message.className = "sc-embed-empty";
    message.textContent = document.body.dataset.scPrivate || "This Statuscord profile is not public.";
    this.root.replaceChildren(message);
    var links = document.querySelector(".sc-share");
    if (links) links.remove();
    document.title = document.body.dataset.scUnavailable || "Profile unavailable · Statuscord";
  };

  Live.prototype.refresh = function () {
    var self = this;
    if (this.withdrawn || !this.fragmentUrl || !sameOrigin(this.fragmentUrl)) return;
    if (this.fetching) {
      this.pending = true;
      return;
    }
    this.fetching = true;
    fetch(this.fragmentUrl, { credentials: "omit", cache: "no-store", headers: { Accept: "text/html" } })
      .then(function (res) {
        if (res.status === 404) self.withdraw();
        return res.ok ? res.text() : null;
      })
      .then(function (html) {
        if (html === null || self.withdrawn) return;
        var doc = new DOMParser().parseFromString(html, "text/html");
        var card = doc.body.firstElementChild;
        if (card) {
          var next = document.importNode(card, true);
          var badges = next.querySelector(".sc-badge-set");
          if (badges && self.root.querySelector(".sc-badge-set[open]")) badges.open = true;
          self.root.replaceChildren(next);
          tick(self.root);
        }
      })
      .catch(function () {})
      .then(function () {
        self.fetching = false;
        if (self.pending) {
          self.pending = false;
          self.schedule();
        }
      });
  };

  Live.prototype.schedule = function () {
    if (this.withdrawn) return;
    var self = this;
    clearTimeout(this.refreshTimer);
    this.refreshTimer = setTimeout(function () {
      self.refresh();
    }, 250);
  };

  Live.prototype.connect = function () {
    var self = this;
    if (this.withdrawn || !this.wsUrl || !this.userId || !/^wss?:\/\//.test(this.wsUrl) || !window.WebSocket) return;
    var ws;
    try {
      ws = new WebSocket(this.wsUrl);
    } catch (e) {
      this.retry();
      return;
    }
    this.ws = ws;
    ws.onmessage = function (event) {
      var msg;
      try {
        msg = JSON.parse(event.data);
      } catch (e) {
        return;
      }
      if (!msg || typeof msg !== "object") return;
      if (msg.op === 1 && msg.d && msg.d.heartbeat_interval) {
        self.attempt = 0;
        ws.send(JSON.stringify({ op: 2, d: { subscribe_to_id: self.userId } }));
        clearInterval(self.heartbeat);
        self.heartbeat = setInterval(function () {
          if (ws.readyState === 1) ws.send(JSON.stringify({ op: 3 }));
        }, Math.max(5000, Number(msg.d.heartbeat_interval) || 30000));
      } else if (msg.op === 0) {
        if (msg.t === "PRESENCE_UPDATE") {
          self.schedule();
        } else if (msg.t === "INIT_STATE") {
          if (!msg.d || !msg.d.user_id) self.withdraw();
          else if (self.connectedOnce) self.schedule(); // reconnected: we may have missed updates
          self.connectedOnce = true;
        }
      }
    };
    ws.onclose = function () {
      clearInterval(self.heartbeat);
      if (!self.withdrawn) self.retry();
    };
    ws.onerror = function () {
      try {
        ws.close();
      } catch (e) {}
    };
  };

  Live.prototype.retry = function () {
    var self = this;
    var delay = Math.min(60000, 1000 * Math.pow(2, this.attempt)) * (0.75 + Math.random() * 0.5);
    this.attempt = Math.min(this.attempt + 1, 8);
    setTimeout(function () {
      self.connect();
    }, delay);
  };

  function start() {
    var roots = document.querySelectorAll("[data-sc-live]");
    roots.forEach(function (root) {
      new Live(root).connect();
      tick(root);
    });
    setInterval(function () {
      if (document.hidden) return;
      roots.forEach(tick);
    }, 1000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
