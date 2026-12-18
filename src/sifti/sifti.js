/* sifti.js: chat histories that keep their newest entry in view.
 *
 * A .sifti-chat-history with data-autoscroll scrolls to its bottom whenever
 * its content changes (entries appended, or a reply growing as it streams
 * in). With data-autoscroll="pinned" (ChatHistory's default) it follows only
 * while the reader is at the bottom, so scrolling up to reread isn't
 * interrupted; scrolling back down resumes following. "always" follows
 * regardless. Also: Ctrl+Enter in a chat input presses its primary action,
 * collapsible panels with an id remember whether the reader opened them, and
 * grids' search boxes filter their grids as you type.
 * Served by Dash with sifti.css (sifti's _js_dist).
 */
(function () {
  "use strict";

  var NEAR_BOTTOM = 40; // pixels from the bottom that still count as "at it"

  function atBottom(list) {
    return list.scrollHeight - list.scrollTop - list.clientHeight < NEAR_BOTTOM;
  }

  function follow(list) {
    var always = list.getAttribute("data-autoscroll") === "always";
    if (always || list.__siftiPinned !== false) {
      list.scrollTop = list.scrollHeight;
      list.__siftiPinned = true;
    }
  }

  function watch(list) {
    if (list.__siftiWatched) {
      return;
    }
    list.__siftiWatched = true;
    list.__siftiPinned = true; // start at the newest entry
    // Remember, as the reader scrolls, whether they're at the bottom: that
    // decides whether new content pulls the view down.
    list.addEventListener("scroll", function () {
      list.__siftiPinned = atBottom(list);
    });
    new MutationObserver(function () {
      follow(list);
    }).observe(list, { childList: true, subtree: true, characterData: true });
    follow(list);
  }

  // Histories can appear at any time (a drawer opening, a page change), so
  // look for them whenever the page changes, at most once per frame.
  var scheduled = false;
  function scan() {
    scheduled = false;
    var lists = document.querySelectorAll(".sifti-chat-history[data-autoscroll]");
    for (var index = 0; index < lists.length; index += 1) {
      watch(lists[index]);
    }
  }
  function schedule() {
    if (!scheduled) {
      scheduled = true;
      window.requestAnimationFrame(scan);
    }
  }

  function start() {
    scan();
    new MutationObserver(schedule).observe(document.body, {
      childList: true,
      subtree: true,
    });
  }

  // Ctrl+Enter (⌘+Enter) in a chat input presses its primary action; plain
  // Enter still adds a line.
  document.addEventListener("keydown", function (event) {
    if (event.key !== "Enter" || !(event.ctrlKey || event.metaKey)) {
      return;
    }
    var input = event.target.closest && event.target.closest(".sifti-chat-input");
    var primary = input && input.querySelector(".sifti-chat-primary");
    if (primary && !primary.disabled) {
      event.preventDefault();
      primary.click();
    }
  });

  // Collapsible panels (Panel(collapsible=True) with an id) remember whether
  // the reader opened or closed them, for the tab's session, so a redraw
  // (Dash replacing the component) keeps their choice. Only the reader's own
  // toggles are remembered: a click on the title row, which Enter and Space
  // on it produce too. Opening as drawn, or as restored, isn't a choice.
  var PANEL = "details.sifti-panel-collapsible[data-sifti-key]";
  var STORE = "sifti-panel:";

  function remembered(panel) {
    try {
      return window.sessionStorage.getItem(STORE + panel.getAttribute("data-sifti-key"));
    } catch (error) {
      return null; // storage unavailable (private modes): panels start as drawn
    }
  }

  function restore(panel) {
    var state = remembered(panel);
    if (state !== null) {
      panel.open = state === "open";
    }
  }

  document.addEventListener(
    "click",
    function (event) {
      var toggle = event.target.closest && event.target.closest(".sifti-panel-toggle");
      var panel = toggle && toggle.parentElement;
      if (panel && panel.matches(PANEL)) {
        panel.setAttribute("data-sifti-chosen", "");
      }
    },
    true,
  );
  document.addEventListener(
    "toggle", // doesn't bubble: caught on its way down
    function (event) {
      var panel = event.target;
      if (!panel.matches || !panel.matches(PANEL) || !panel.hasAttribute("data-sifti-chosen")) {
        return;
      }
      panel.removeAttribute("data-sifti-chosen");
      try {
        window.sessionStorage.setItem(
          STORE + panel.getAttribute("data-sifti-key"),
          panel.open ? "open" : "closed",
        );
      } catch (error) {
        // storage unavailable: the choice holds until the next redraw
      }
    },
    true,
  );

  function restoreAdded(records) {
    for (var i = 0; i < records.length; i++) {
      var added = records[i].addedNodes;
      for (var j = 0; j < added.length; j++) {
        var node = added[j];
        if (node.nodeType !== 1) {
          continue;
        }
        if (node.matches(PANEL)) {
          restore(node);
        }
        node.querySelectorAll(PANEL).forEach(restore);
      }
    }
  }

  // Applied as panels are inserted, before the browser paints them, so a
  // remembered panel never flashes shut and open again.
  new MutationObserver(restoreAdded).observe(document.documentElement, {
    childList: true,
    subtree: true,
  });
  document.querySelectorAll(PANEL).forEach(restore);

  // Grids' search boxes (sifti.grid, search=True): typing filters the grid on
  // every column, ignoring case, through AG Grid's quick filter, all in the
  // page. A box's id names its grid: {"type": "sifti-grid-search", "grid":
  // <the grid's id, as the page writes it>}. A listener here rather than a
  // Dash callback: Dash hands callbacks registered at import to the first
  // app that starts, so a second app in the same process wouldn't get it.
  var GRID_SEARCH = "sifti-grid-search";

  // The grid a search box names: from the id on the div sifti wraps around
  // the box's <input> (found by walking up from the <input>, however a
  // version of Dash draws its input inside).
  function searchedGrid(input) {
    for (var node = input; node && node.nodeType === 1; node = node.parentElement) {
      if (!node.id) {
        continue;
      }
      try {
        var id = JSON.parse(node.id);
        if (id && id.type === GRID_SEARCH && id.grid) {
          return id.grid;
        }
      } catch (error) {
        // an id that isn't JSON: not a box sifti made; keep looking up
      }
    }
    return null;
  }

  function filterGrid(input, grid) {
    var grids = window.dash_ag_grid;
    if (!grids) {
      return;
    }
    var text = input.value || "";
    var found;
    try {
      // getApiAsync waits for a grid still being drawn; older Dash AG Grids
      // have only getApi.
      found = grids.getApiAsync
        ? grids.getApiAsync(grid)
        : Promise.resolve(grids.getApi(grid));
    } catch (error) {
      return; // no such grid on the page
    }
    found
      .then(function (api) {
        if (api) {
          api.setGridOption("quickFilterText", text);
        }
      })
      .catch(function () {});
  }

  document.addEventListener("input", function (event) {
    var input = event.target;
    if (!input || input.tagName !== "INPUT") {
      return;
    }
    var grid = searchedGrid(input);
    if (grid) {
      filterGrid(input, grid);
    }
  });

  // Pins (sifti.pins): a click on a pin control pins or unpins its item in
  // the person's profile, through the server's pins route (sifti.profile),
  // shown at once and put back if the server says no. No Dash callback, so
  // it works the same in a grid's cells (SiftiPin, below). Caught on the way
  // down, so a row or card holding the pin never takes its click.
  var PIN = ".sifti-pin";

  function dashPrefix() {
    try {
      var config = JSON.parse(document.getElementById("_dash-config").textContent);
      return config.requests_pathname_prefix || "/";
    } catch (error) {
      return "/";
    }
  }

  function sendPin(kind, item, title, on) {
    return fetch(dashPrefix().replace(/\/$/, "") + "/_sifti/pins", {
      method: "POST",
      credentials: "same-origin",
      // The header the route requires: another site's page can't send it.
      headers: { "Content-Type": "application/json", "X-Sifti-Pin": "1" },
      body: JSON.stringify({ kind: kind, item: item, title: title || null, on: on }),
    }).then(function (response) {
      if (!response.ok) {
        throw new Error("not pinned: " + response.status);
      }
      return response.json().then(function (saved) {
        tellPinEvents({
          kind: kind,
          item: item,
          title: title || null,
          on: saved && typeof saved.on === "boolean" ? saved.on : on,
          time: Date.now(),
        });
        return saved;
      });
    });
  }

  // PinEvents (sifti.pins): each pin the server saved is written to every
  // PinEvents store on the page, so the app's callbacks hear of it. Only
  // after the server agrees: a refused pin is put back, and never told.
  function tellPinEvents(event) {
    var setProps = window.dash_clientside && window.dash_clientside.set_props;
    if (!setProps) {
      return;  // an older Dash, without set_props: nothing to write to
    }
    document.querySelectorAll("[data-sifti-pin-events]").forEach(function (holder) {
      try {
        setProps(JSON.parse(holder.getAttribute("data-sifti-pin-events")), {
          data: event,
        });
      } catch (error) {
        // A store gone from the page since: the next one still hears.
      }
    });
  }

  function showPinned(button, on) {
    button.setAttribute("aria-pressed", on ? "true" : "false");
    var word = button.getAttribute(on ? "data-sifti-pin-on" : "data-sifti-pin-off");
    if (word) {
      button.title = word;
    }
  }

  document.addEventListener(
    "click",
    function (event) {
      var button = event.target.closest && event.target.closest(PIN);
      // A grid's pins handle their own clicks (they update the row too).
      if (!button || button.disabled || button.hasAttribute("data-sifti-pin-grid")) {
        return;
      }
      event.preventDefault();
      event.stopPropagation();
      var on = button.getAttribute("aria-pressed") !== "true";
      showPinned(button, on);
      sendPin(
        button.getAttribute("data-sifti-pin-kind"),
        button.getAttribute("data-sifti-pin-item"),
        button.getAttribute("data-sifti-pin-title"),
        on,
      ).catch(function () {
        showPinned(button, !on);
      });
    },
    true,
  );

  // A grid's pin column (sifti.pins.pin_column): a cell renderer for Dash AG
  // Grid, the cell's value saying whether the row's item is pinned.
  var gridFunctions = (window.dashAgGridComponentFunctions =
    window.dashAgGridComponentFunctions || {});
  gridFunctions.SiftiPin = function (props) {
    var React = window.React;
    var on = Boolean(props.value);
    var row = props.data || {};
    var item = row[props.itemField || "id"];
    var title = props.titleField ? row[props.titleField] : null;
    return React.createElement(
      "button",
      {
        type: "button",
        className: "sifti-pin",
        "aria-pressed": on ? "true" : "false",
        "aria-label": props.offWord || "Pin",
        title: on ? props.onWord || "Pinned" : props.offWord || "Pin",
        "data-sifti-pin-grid": "",
        onClick: function (event) {
          event.stopPropagation();
          var field = props.colDef.field;
          props.node.setDataValue(field, !on);
          sendPin(props.kind, String(item), title, !on).catch(function () {
            props.node.setDataValue(field, on);
          });
        },
      },
      React.createElement("span", { className: "sifti-pin-icon", "aria-hidden": "true" }),
    );
  };

  // Remembered docks (sifti.shell's Sheets(remember=True)): when the person
  // lets go of a dock's corner, its group's docks' widths are saved in their
  // profile, through the preference route. Only shown docks count, and only
  // a width that changed is sent.
  var REMEMBERED_DOCK = ".sifti-dock[data-sifti-widths]";

  function saveDockWidths() {
    var groups = {};
    document.querySelectorAll(REMEMBERED_DOCK).forEach(function (dock) {
      if (dock.hidden || !dock.offsetWidth) {
        return;
      }
      var key = dock.getAttribute("data-sifti-widths");
      var width = Math.round(dock.offsetWidth);
      var group = (groups[key] = groups[key] || { widths: {}, changed: false });
      group.widths[dock.getAttribute("data-sifti-side")] = width;
      if (String(width) !== dock.getAttribute("data-sifti-sent")) {
        group.changed = true;
        dock.setAttribute("data-sifti-sent", String(width));
      }
    });
    Object.keys(groups).forEach(function (key) {
      if (!groups[key].changed) {
        return;
      }
      fetch(dashPrefix().replace(/\/$/, "") + "/_sifti/preference", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Sifti-Preference": "1" },
        body: JSON.stringify({ key: key, value: groups[key].widths }),
      }).catch(function () {
        // not saved: the width holds until the page is drawn again
      });
    });
  }

  // A dock's corner is let go of with a pointer up (anywhere: the pointer
  // may leave the dock while dragging). Measured once the layout settles.
  var dockTimer = null;
  function dockLetGo() {
    if (!document.querySelector(REMEMBERED_DOCK)) {
      return;
    }
    clearTimeout(dockTimer);
    dockTimer = setTimeout(saveDockWidths, 150);
  }
  document.addEventListener("pointerup", dockLetGo, true);
  document.addEventListener("mouseup", dockLetGo, true);
  // Widths a page opens with are already saved (or the group's own).
  function noteDockWidths() {
    document.querySelectorAll(REMEMBERED_DOCK).forEach(function (dock) {
      if (!dock.hasAttribute("data-sifti-sent") && dock.offsetWidth) {
        dock.setAttribute("data-sifti-sent", String(Math.round(dock.offsetWidth)));
      }
    });
  }
  document.addEventListener("pointerdown", noteDockWidths, true);
  document.addEventListener("mousedown", noteDockWidths, true);

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
