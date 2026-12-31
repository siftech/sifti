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

  // A grid's API, waited for while it's drawn (getApiAsync; older Dash AG
  // Grids have only getApi): a promise of it, or of null.
  function gridApi(grid) {
    var grids = window.dash_ag_grid;
    if (!grids) {
      return Promise.resolve(null);
    }
    try {
      return Promise.resolve(
        grids.getApiAsync ? grids.getApiAsync(grid) : grids.getApi(grid),
      ).catch(function () {
        return null;
      });
    } catch (error) {
      return Promise.resolve(null);
    }
  }

  // The search box sifti made for a grid, if it has one.
  function searchBoxOf(grid) {
    var boxes = document.querySelectorAll("." + GRID_SEARCH);
    for (var index = 0; index < boxes.length; index++) {
      if (searchedGrid(boxes[index]) === grid) {
        return boxes[index].querySelector("input");
      }
    }
    return null;
  }

  // One row of a grid shown (sifti.grid.reveal_row): its search box emptied,
  // its filters cleared, the row (waited for, while the grid draws or its
  // rows arrive) turned to, scrolled to the middle, and flashed.
  var REVEAL_TRIES = 25;
  var REVEAL_WAIT = 100; // ms between tries: 2.5 s at most
  function reveal(request) {
    var noUpdate = window.dash_clientside ? window.dash_clientside.no_update : null;
    if (!request || !request.grid || request.row === undefined) {
      return noUpdate;
    }
    gridApi(request.grid).then(function (api) {
      if (!api) {
        return;
      }
      var box = searchBoxOf(request.grid);
      if (box) {
        box.value = "";
      }
      api.setGridOption("quickFilterText", "");
      api.setFilterModel(null);
      var tries = 0;
      (function find() {
        var node = api.getRowNode(String(request.row));
        if (!node || node.rowIndex === null || node.rowIndex === undefined) {
          if (++tries < REVEAL_TRIES) {
            setTimeout(find, REVEAL_WAIT);
          }
          return;
        }
        if (api.getGridOption("pagination")) {
          api.paginationGoToPage(
            Math.floor(node.rowIndex / api.paginationGetPageSize()),
          );
        }
        api.ensureNodeVisible(node, "middle");
        api.flashCells({ rowNodes: [node] });
      })();
    });
    return noUpdate;
  }
  window.dash_clientside = window.dash_clientside || {};
  window.dash_clientside.sifti = Object.assign(window.dash_clientside.sifti || {}, {
    reveal: reveal,
  });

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

  // A row's button (sifti.grid.action_column): labeled with the cell's value,
  // none where it's empty. A click hands the grid the column's action
  // (dash-ag-grid's setData sets cellRendererData, with the row's id), and
  // leaves the row's selection as it was. A label with a color (the
  // column's colors) is drawn in it, on a light tint of it.
  gridFunctions.SiftiAction = function (props) {
    var React = window.React;
    if (props.value === null || props.value === undefined || props.value === "") {
      return null;
    }
    var label = String(props.value);
    var color = props.colors && props.colors[label];
    var style = color
      ? {
          color: color,
          background: "color-mix(in srgb, " + color + " 14%, transparent)",
          opacity: 1,
        }
      : undefined;
    return React.createElement(
      "button",
      {
        type: "button",
        className: props.className || "sifti-grid-action",
        style: style,
        onClick: function (event) {
          event.stopPropagation();
          props.setData(props.action || props.colDef.field);
        },
      },
      label,
    );
  };

  // A cell linking to its row's page (sifti.grid.linked): the cell's text, a
  // link to the address in the row's hrefField, or plain text where there's
  // none (or it isn't a path or an http(s) URL: never a script); in a new
  // tab with newTab (and no hold on this page: noopener). Clicking it leaves
  // the row's selection as it was.
  var SAFE_HREF = /^(\/(?!\/)|https?:\/\/|[?#])/i;  // not //host
  gridFunctions.SiftiLink = function (props) {
    var React = window.React;
    var text = props.value === null || props.value === undefined ? "" : String(props.value);
    var href = props.data && props.hrefField ? props.data[props.hrefField] : null;
    if (!href || !SAFE_HREF.test(String(href))) {
      return text;
    }
    return React.createElement(
      "a",
      {
        className: props.className || "sifti-grid-link",
        href: String(href),
        target: props.newTab ? "_blank" : undefined,
        rel: props.newTab ? "noopener noreferrer" : undefined,
        onClick: function (event) {
          event.stopPropagation();
        },
      },
      text,
    );
  };

  // A row's menu (sifti.grid.menu_column): the browser's own select, so the
  // grid never clips it, showing the column's prompt until a choice; a
  // choice hands the grid its value (setData: cellRendererData, with the
  // row's id), and the menu shows the prompt again. None where the cell
  // holds no choices. Clicks stay in the menu (the row isn't selected).
  gridFunctions.SiftiMenu = function (props) {
    var React = window.React;
    var choices = Array.isArray(props.value) ? props.value : [];
    if (!choices.length) {
      return null;
    }
    var keep = function (event) {
      event.stopPropagation();
    };
    var options = [
      React.createElement(
        "option",
        { key: "", value: "", disabled: true },
        props.prompt || "\u22ef",
      ),
    ].concat(
      choices.map(function (choice) {
        var value = typeof choice === "object" ? choice.value : choice;
        var label = typeof choice === "object" ? choice.label : choice;
        return React.createElement(
          "option",
          { key: String(value), value: String(value) },
          String(label),
        );
      }),
    );
    return React.createElement(
      "select",
      {
        className: props.className || "sifti-grid-menu",
        value: "",
        onClick: keep,
        onMouseDown: keep,
        onKeyDown: keep,
        onChange: function (event) {
          var chosen = event.target.value;
          event.target.value = "";
          if (chosen) {
            props.setData(chosen);
          }
        },
      },
      options,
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

  // Emphasis on hover (sifti.style.set_emphasis; DriftChart asks for it): in
  // a chart whose meta asks, hovering a trace, its legend entry, or a label
  // named for its group (an annotation whose `name` is the group) fades every
  // other legend group, its traces, entries, and labels, to EMPHASIS_FADE of
  // their opacity, and leaving puts them back. Traces and labels without a
  // group (the chart's frame) stay as they are. Only how the drawn SVG looks
  // changes: no Plotly redraw (which would reset hovering and rebuild the
  // entry under the mouse), no Dash callback, and the figure Dash holds is
  // unchanged. Plotly has no event for hovering a legend entry, so entries
  // and labels are watched here; traces report themselves (plotly_hover).
  // Labels follow their group out of sight too: hidden while a legend click
  // has hidden every trace of the group, shown again with them.
  var EMPHASIS_FADE = 0.2;

  function wantsEmphasis(graph) {
    var meta = graph && graph.layout && graph.layout.meta;
    return !!(meta && meta.sifti && meta.sifti.emphasis);
  }

  // The trace a drawn trace or legend entry stands for: Plotly binds each to
  // its data (d3's __data__, [calcdata], whose first holds the trace).
  function drawnTrace(element) {
    var datum = element.__data__;
    return (datum && datum[0] && datum[0].trace) || null;
  }

  // An element's opacity: faded (its own times EMPHASIS_FADE), or its own.
  function fade(element, faded) {
    if (element._siftiOwnOpacity === undefined) {
      element._siftiOwnOpacity = element.style.opacity;
    }
    var own = element._siftiOwnOpacity;
    element.style.opacity = faded
      ? String((own === "" ? 1 : Number(own)) * EMPHASIS_FADE)
      : own;
  }

  // Fade every group but `group` (null: none faded).
  function emphasize(graph, group) {
    if (graph._siftiEmphasized === group) {
      return;
    }
    graph._siftiEmphasized = group;
    applyEmphasis(graph);
  }

  // The chart's emphasis, put on what's drawn now: again after each Plotly
  // redraw (plotly_afterplot), which replaces the drawn traces, entries, and
  // labels with fresh ones (Dash can redraw a graph as its hoverData
  // changes; so do zooming and legend clicks).
  function applyEmphasis(graph) {
    var group = graph._siftiEmphasized || null;
    graph.querySelectorAll(".trace, .legend .traces").forEach(function (element) {
      var trace = drawnTrace(element);
      if (trace && trace.legendgroup) {
        fade(element, !!group && trace.legendgroup !== group);
      }
    });
    var notes = (graph.layout && graph.layout.annotations) || [];
    var hidden = hiddenGroups(graph);
    graph.querySelectorAll(".annotation").forEach(function (element) {
      var note = notes[Number(element.getAttribute("data-index"))];
      if (note && note.name) {
        fade(element, !!group && note.name !== group);
        // A label follows its group out of sight, too: hidden while every
        // trace of the group is (a legend click), shown again with them.
        element.style.display = hidden[note.name] ? "none" : "";
      }
    });
  }

  // The groups whose every trace is hidden (Plotly's visible: "legendonly",
  // as a legend click leaves it, or false): {group: true}.
  function hiddenGroups(graph) {
    var shown = {};
    var hidden = {};
    (graph.data || []).forEach(function (trace) {
      var group = trace.legendgroup;
      if (!group) {
        return;
      }
      if (trace.visible === "legendonly" || trace.visible === false) {
        hidden[group] = true;
      } else {
        shown[group] = true;
      }
    });
    Object.keys(shown).forEach(function (group) {
      delete hidden[group];
    });
    return hidden;
  }

  // The group a legend entry or a label stands for, or null.
  function hoveredGroup(graph, target) {
    var entry = target.closest(".legend .traces");
    if (entry) {
      // Plotly binds each entry to its trace (d3's __data__); failing that,
      // its text names the trace.
      var trace = drawnTrace(entry);
      if (!trace) {
        var text = entry.querySelector(".legendtext");
        var name = text ? text.textContent : null;
        trace = (graph.data || []).filter(function (each) {
          return each.name === name;
        })[0];
      }
      return (trace && trace.legendgroup) || null;
    }
    var label = target.closest(".annotation");
    if (label) {
      var notes = (graph.layout && graph.layout.annotations) || [];
      var note = notes[Number(label.getAttribute("data-index"))];
      return (note && note.name) || null;
    }
    return null;
  }

  // A chart's traces report hovering themselves, once listened to.
  function listenForHover(graph) {
    if (graph._siftiEmphasisHeard || typeof graph.on !== "function") {
      return;
    }
    graph._siftiEmphasisHeard = true;
    graph.on("plotly_hover", function (event) {
      var point = event && event.points && event.points[0];
      emphasize(graph, (point && point.data && point.data.legendgroup) || null);
    });
    graph.on("plotly_unhover", function () {
      emphasize(graph, null);
    });
    graph.on("plotly_afterplot", function () {
      applyEmphasis(graph);
    });
    // A legend click (or double-click) restyles the traces' visibility.
    graph.on("plotly_restyle", function () {
      applyEmphasis(graph);
    });
    applyEmphasis(graph); // a chart drawn with a group already hidden
  }

  document.addEventListener("mouseover", function (event) {
    var target = event.target;
    var graph = target && target.closest ? target.closest(".js-plotly-plot") : null;
    if (!graph || !wantsEmphasis(graph)) {
      return;
    }
    listenForHover(graph);
    var group = hoveredGroup(graph, target);
    if (group) {
      emphasize(graph, group);
    }
  });

  document.addEventListener("mouseout", function (event) {
    var target = event.target;
    var graph = target && target.closest ? target.closest(".js-plotly-plot") : null;
    if (!graph || !wantsEmphasis(graph) || !hoveredGroup(graph, target)) {
      return;
    }
    // Leaving a legend entry or label for something that isn't the same one.
    var into = event.relatedTarget;
    var same = into && graph.contains(into) && hoveredGroup(graph, into);
    if (same !== hoveredGroup(graph, target)) {
      emphasize(graph, same || null);
    }
  });

  // Date range sliders (sifti.date_slider). The thumb's label shows its
  // date, not its seconds since 1970 (Mantine takes the label as a function,
  // which Python names: {"function": "siftiEpochDate"}), in UTC, as an app
  // reads the bounds: "2026-12-24".
  window.dashMantineFunctions = Object.assign(window.dashMantineFunctions || {}, {
    siftiEpochDate: function (seconds) {
      return new Date(seconds * 1000).toISOString().slice(0, 10);
    },
  });

  // The slider drags (its value follows), and once let go its range is
  // written to its released holder, for a callback too slow to run at each
  // step; only if the range changed. Let go: a drag or a click on the track
  // (pointer up), or the keys that move a thumb (key up). Read from the
  // page as Mantine drew it last (its hidden inputs, else its thumbs), so
  // no Dash request is made while it's dragged, and a range the server set
  // is never taken for one the person chose.
  var DATE_SLIDER = "[data-sifti-date-slider]";
  var SLIDER_KEYS = {
    ArrowLeft: true,
    ArrowRight: true,
    ArrowUp: true,
    ArrowDown: true,
    Home: true,
    End: true,
    PageUp: true,
    PageDown: true,
  };
  var sliding = null; // the slider being moved: its box, and its range before

  function numbers(values) {
    var found = [];
    values.forEach(function (value) {
      String(value || "")
        .split(",")
        .forEach(function (part) {
          if (part.trim() !== "" && isFinite(Number(part))) {
            found.push(Number(part));
          }
        });
    });
    return found;
  }

  function sliderRange(box) {
    var hidden = numbers(
      Array.prototype.map.call(box.querySelectorAll('input[type="hidden"]'), function (
        input,
      ) {
        return input.value;
      }),
    );
    if (hidden.length === 2) {
      return hidden;
    }
    var thumbs = numbers(
      Array.prototype.map.call(box.querySelectorAll('[role="slider"]'), function (thumb) {
        return thumb.getAttribute("aria-valuenow");
      }),
    );
    if (thumbs.length === 2) {
      return thumbs.sort(function (first, second) {
        return first - second;
      });
    }
    return null;
  }

  function startSliding(target) {
    var box = target && target.closest ? target.closest(DATE_SLIDER) : null;
    if (box && !sliding) {
      sliding = { box: box, before: JSON.stringify(sliderRange(box)) };
    }
  }

  function stopSliding() {
    var was = sliding;
    sliding = null;
    if (!was) {
      return;
    }
    // Once Mantine has drawn the last step (it may draw after this event).
    setTimeout(function () {
      var range = sliderRange(was.box);
      var setProps = window.dash_clientside && window.dash_clientside.set_props;
      if (!range || JSON.stringify(range) === was.before || !setProps) {
        return; // unmoved (or a disabled slider), or an older Dash
      }
      try {
        setProps(JSON.parse(was.box.getAttribute("data-sifti-date-slider")), {
          title: JSON.stringify(range),
        });
      } catch (error) {
        // The slider's page gone since: nothing to tell.
      }
    }, 0);
  }

  document.addEventListener(
    "pointerdown",
    function (event) {
      startSliding(event.target);
    },
    true,
  );
  document.addEventListener("pointerup", stopSliding, true);
  document.addEventListener("pointercancel", stopSliding, true);
  document.addEventListener(
    "keydown",
    function (event) {
      if (SLIDER_KEYS[event.key]) {
        startSliding(event.target);
      }
    },
    true,
  );
  document.addEventListener(
    "keyup",
    function (event) {
      if (SLIDER_KEYS[event.key]) {
        stopSliding();
      }
    },
    true,
  );

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
