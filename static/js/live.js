// Live updates on the trip page (#21). Works alongside htmx (static/js/htmx.min.js).
// Nothing here sets content from the server's data except fixed messages below.
(function () {
  // Tell the server which version of the trip this page shows (see trips/live.py).
  document.addEventListener("htmx:configRequest", function (event) {
    var watch = document.getElementById("trip-watch");
    if (watch) event.detail.headers["X-Trip-Version"] = watch.dataset.version;
  });

  function showProblem(message) {
    var box = document.getElementById("live-error");
    if (!box) return;
    box.querySelector("[data-message]").textContent = message;
    box.hidden = false;
  }

  function isWatcher(event) {
    // The background check stays quiet when it fails (e.g. the server is waking up).
    return event.detail.elt && event.detail.elt.id === "trip-watch";
  }

  // A signed-out person's click comes back as the login page: go there instead of
  // pasting it into the trip page, and come back to this page after signing in.
  // The background check never navigates away, so nothing half-typed is lost; it just
  // ignores the answer, and the person's next click takes them to the login page.
  document.addEventListener("htmx:beforeSwap", function (event) {
    var url = event.detail.xhr.responseURL || "";
    if (new URL(url, location.href).pathname !== "/login/") return;
    event.detail.shouldSwap = false;
    if (isWatcher(event)) return;
    location.href = "/login/?next=" + encodeURIComponent(location.pathname);
  });

  document.addEventListener("htmx:responseError", function (event) {
    if (isWatcher(event)) return;
    var status = event.detail.xhr.status;
    if (status === 403) {
      showProblem("You don't have permission to do that.");
    } else if (status === 404) {
      showProblem("That's no longer available. Refresh the page to see the latest.");
    } else {
      showProblem("Something went wrong, so that change wasn't saved. Please refresh the page and try again.");
    }
  });

  document.addEventListener("htmx:sendError", function (event) {
    if (isWatcher(event)) return;
    showProblem("Couldn't reach the server, so that change wasn't saved. Check your connection and try again.");
  });
})();
