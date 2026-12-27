/* 教材进度不包含独立实验和导读。 */
(function (root) {
  "use strict";

  var ZOOM_KEY = "py-learn:ui-zoom:v1";
  var ZOOM_MIN = 0.75;
  var ZOOM_MAX = 1.75;
  var ZOOM_STEP = 0.05;
  var zoom = 1;

  function clampZoom(v) {
    return Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Math.round(v * 100) / 100));
  }

  function readZoom() {
    try {
      var v = parseFloat(localStorage.getItem(ZOOM_KEY) || "");
      if (Number.isFinite(v)) return clampZoom(v);
    } catch (e) {
      /* 忽略 */
    }
    return 1;
  }

  function measureViewport() {
    document.documentElement.style.setProperty("--reading-height", window.innerHeight / zoom + "px");
  }

  function paintZoom() {
    document.documentElement.style.zoom = String(zoom);
    measureViewport();
    document.querySelectorAll("[data-zoom-label]").forEach(function (el) {
      el.textContent = Math.round(zoom * 100) + "%";
    });
    document.querySelectorAll("[data-zoom='out']").forEach(function (btn) {
      btn.disabled = zoom <= ZOOM_MIN;
    });
    document.querySelectorAll("[data-zoom='in']").forEach(function (btn) {
      btn.disabled = zoom >= ZOOM_MAX;
    });
  }

  function setZoom(v) {
    zoom = clampZoom(v);
    try {
      localStorage.setItem(ZOOM_KEY, String(zoom));
    } catch (e) {
      /* 持久化失败不影响当次 */
    }
    paintZoom();
  }

  function initHeaderProgress() {
    var host = document.querySelector("[data-header-progress]");
    var h = root.PYDom && root.PYDom.h;
    if (!host || !root.PYLearnState || !h || !root.PY_LEARN) return;
    var chapters = [];
    root.PY_LEARN.index.modules.forEach(function (m) {
      chapters = chapters.concat(m.chapters);
    });
    var total = chapters.length;
    if (total <= 0) return;

    var label = h("div", { class: "hp-label", text: "进度 0/" + total });
    var bar = root.PYDom.progressBar(0, total, "sm");
    var link = h("a", { class: "header-progress", href: (root.SITE_ROOT || "./") + "index.html" }, [label, bar]);
    host.appendChild(link);

    function refresh() {
      var done = chapters.filter(function (c) {
        return root.PYLearnState.isComplete(c.id);
      }).length;
      label.textContent = "已读 " + done + "/" + total;
      link.title = "已读 " + done + " / " + total + " 章";
      bar.setAttribute("aria-valuenow", String(done));
      var fill = bar.querySelector(".progress-fill");
      if (fill) fill.style.width = Math.min(100, Math.round((done / total) * 100)) + "%";
    }
    root.PYLearnState.subscribeProgress(refresh);
    refresh();
  }

  document.addEventListener("DOMContentLoaded", function () {
    zoom = readZoom();
    paintZoom();
    window.addEventListener("resize", measureViewport);
    new ResizeObserver(([entry]) => {
      document.documentElement.style.setProperty("--bar-height", entry.target.offsetHeight + "px");
    }).observe(document.querySelector(".topbar"));

    document.querySelectorAll("[data-zoom]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var kind = btn.getAttribute("data-zoom");
        if (kind === "in") setZoom(zoom + ZOOM_STEP);
        else if (kind === "out") setZoom(zoom - ZOOM_STEP);
        else setZoom(1);
      });
    });

    window.addEventListener("keydown", function (e) {
      if (!(e.metaKey || e.ctrlKey)) return;
      if (e.key === "=" || e.key === "+") {
        e.preventDefault();
        setZoom(zoom + ZOOM_STEP);
      } else if (e.key === "-" || e.key === "_") {
        e.preventDefault();
        setZoom(zoom - ZOOM_STEP);
      } else if (e.key === "0") {
        e.preventDefault();
        setZoom(1);
      }
    });

    var gestureBase = null;
    window.addEventListener("gesturestart", function () {
      gestureBase = zoom;
    });
    window.addEventListener("gesturechange", function (e) {
      var ge = e;
      if (gestureBase == null) gestureBase = zoom;
      if (typeof ge.preventDefault === "function") ge.preventDefault();
      if (typeof ge.scale === "number") setZoom(gestureBase * ge.scale);
    });

    initHeaderProgress();
  });
})(typeof globalThis !== "undefined" ? globalThis : this);
