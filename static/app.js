(function () {
  var root = document.documentElement;

  /* Theme: "light", "dark" or "system" (follows the device). */
  function storedTheme() {
    try { return localStorage.getItem("dd-theme") || "system"; } catch (error) { return "system"; }
  }
  function applyTheme(choice) {
    try {
      if (choice === "system") localStorage.removeItem("dd-theme");
      else localStorage.setItem("dd-theme", choice);
    } catch (error) {}
    var dark = choice === "system" ? matchMedia("(prefers-color-scheme: dark)").matches : choice === "dark";
    root.dataset.theme = dark ? "dark" : "light";
    document.querySelectorAll("[data-theme-set]").forEach(function (button) {
      button.classList.toggle("active", button.dataset.themeSet === choice);
    });
    document.querySelectorAll("[data-theme-label]").forEach(function (label) {
      label.textContent = dark ? "Light theme" : "Dark theme";
    });
  }
  applyTheme(storedTheme());
  document.addEventListener("click", function (event) {
    var set = event.target.closest("[data-theme-set]");
    if (set) applyTheme(set.dataset.themeSet);
    if (event.target.closest("[data-theme-toggle]")) applyTheme(root.dataset.theme === "dark" ? "light" : "dark");
    if (event.target.closest("[data-sidebar-toggle]")) document.body.classList.toggle("menu-open");
    else if (!event.target.closest(".sidebar")) document.body.classList.remove("menu-open");
  });

  /* Tabs: every page you open stays in the bar until you close it. */
  var bar = document.getElementById("tabs");
  if (!bar) return;
  var KEY = "dd-tabs";
  var LIMIT = 8;
  var here = location.pathname;
  var tabs = [];
  try { tabs = JSON.parse(localStorage.getItem(KEY)) || []; } catch (error) {}
  if (!Array.isArray(tabs)) tabs = [];

  var current = tabs.find(function (tab) { return tab.path === here; });
  if (!current) {
    current = { path: here };
    tabs.push(current);
  }
  current.title = document.body.dataset.tabTitle || "Page";
  current.href = location.pathname + location.search;
  while (tabs.length > LIMIT) {
    tabs.splice(tabs[0] === current ? 1 : 0, 1);
  }

  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(tabs)); } catch (error) {}
  }
  function close(tab) {
    var index = tabs.indexOf(tab);
    tabs.splice(index, 1);
    save();
    if (tab === current) {
      var next = tabs[index - 1] || tabs[0];
      location.href = next ? next.href : "/";
    } else {
      render();
    }
  }
  function render() {
    bar.textContent = "";
    tabs.forEach(function (tab) {
      var link = document.createElement("a");
      link.className = "tab" + (tab === current ? " active" : "");
      link.href = tab.href;
      var title = document.createElement("span");
      title.textContent = tab.title;
      link.appendChild(title);
      if (tabs.length > 1) {
        var button = document.createElement("button");
        button.type = "button";
        button.className = "tab-close";
        button.setAttribute("aria-label", "Close " + tab.title);
        button.textContent = "×";
        button.addEventListener("click", function (event) {
          event.preventDefault();
          close(tab);
        });
        link.appendChild(button);
      }
      bar.appendChild(link);
    });
    var active = bar.querySelector(".active");
    if (active && active.scrollIntoView) active.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
  save();
  render();

  document.querySelectorAll("[data-clear-tabs]").forEach(function (form) {
    form.addEventListener("submit", function () {
      try { localStorage.removeItem(KEY); } catch (error) {}
    });
  });
})();
