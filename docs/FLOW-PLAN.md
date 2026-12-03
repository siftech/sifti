# sifti-flow: a plan for a React Flow component

**Status: planned, not started.** Nothing below has been built. This records
what was decided (November 2026), why, and how to proceed, so the work can be
picked up later, by anyone, without the conversations that produced it.

**Starting point: step 1** (browser tests for sifti), which needs no
JavaScript build and decides whether the rest is feasible.

## Context

arakni draws its workflow and provenance graphs with
[dash-flows](https://github.com/pip-install-python/dash-flows) (1.3.0, MIT), a
Dash wrapper of [React Flow](https://github.com/xyflow/xyflow)
(`@xyflow/react`). Its contract with dash-flows is small and has been stable
across twenty-odd arakni releases: one `DashFlows` component (`fitView`,
`showControls`, `showMiniMap`, `showBackground`, `colorMode="system"`), whole
`nodes` and `edges` arrays written from Python, four events read
(`clickedNode`, `clickedEdge`, `selectedNodes`, `paneClickPosition`), and the
`resizable` node type for cards, whose content is a tree of plain elements in
`data.label`. Everything spatial is computed in Python: positions, sizes
(estimated from character counts), handle positions, port-label room.

The question was whether a React Flow wrapper belongs in sifti, and whether to
extend dash-flows or build anew.

## arakni's needs, in its priority order

From arakni's brief (`dash-flows-pain-points.md`, with `adapter.py`,
`flow.py`, `arakni.css`):

1. **Client-side layout on measured sizes** (ELK), with Python sending nodes,
   edges, ports, and grouping, never coordinates. This retires the size
   estimates (per-character widths calibrated from screenshots), the padding
   estimated in both Python and CSS, and the whitespace bugs.
2. **A card node type** with named slots (title, chip, badges, tags, body rows,
   purpose, detail), ports as data (name, side, label), and a corner count
   badge, themed from sifti's theme.
3. **A color and a strength per node and edge** (a confidence's color, from
   `sifti.theme.color_at`, and its intensity), filling the node (tint, title
   bar, border) and the edge (cased stroke), so arakni passes values, not CSS.
4. **Client-side interaction:** neighbor highlighting on hover and selection;
   faded (implied) edges restored when either end is selected.
5. **Partial updates,** or diffing, and memoized rendering.
6. **The same four events** as now.
7. **A rendering test harness.**

Added in arakni's response, the rest of what it relies on today:

- **Containers:** a Task drawn as a group around its sub-steps, laid out as
  compound nodes.
- **Icon-only nodes:** servers, people, and plans as icons with tags, with
  their own size rules.
- **Port nodes,** for a workflow's inputs and outputs.
- **Edge states:** labels shown, hidden, and restored; arrow markers; dashed
  (planned or permitted) and faded (implied) edges, besides cased confidence
  edges.
- **The canvas basics:** minimap, controls, background, `fitView`, dark mode,
  multi-selection, pane clicks.

arakni's view building (which nodes and edges to show, and why: the
provenance view, folding, fading, legends) stays in arakni; only rendering,
sizing, and layout move.

**Scale** (arakni's estimate, not a measurement): one run draws 5 to 11 nodes
(workflow view) and 24 to 48 (provenance view), with up to 84 edges. Provenance
accumulates across runs and retries: a session of 5 to 10 runs reaches 150 to
400 nodes, and threads spanning sessions go further. **Design for 400+ nodes.**

## What dash-flows' source shows

Read from dash-flows 1.3.0 (React Flow 12.11, elkjs 0.9, zustand; one
3,400-line `DashFlows.react.js` plus node and edge types). File references are
to its `src/lib/`:

1. **`data.label` doesn't go through Dash's renderer.** `ResizableNode.js`
   (`renderDashComponent`) rebuilds Dash components itself, looking up
   component classes and creating them directly through Dash internals
   (`window.dash_component_api.getLayout`, `_dashprivate_layout`), so
   components inside cards aren't wired into Dash as usual. Its content area
   is `overflow: auto`, clipping anything positioned outside it. (arakni's own
   CSS made this worse, forcing `overflow: hidden !important` to suppress
   scrollbars at large text sizes; either clips a corner badge.)
2. **Node and edge types are fixed** in the bundle: constant maps in
   `DashFlows.react.js` (eight node types, nine edge types). Nothing can be
   registered from Python.
3. **Its ELK layout doesn't use measured sizes.** `hooks/elkLayout.js` lays out
   with each node's `style.width` and `style.height` from Python (minimum 150
   by 50). React Flow's measurements (`node.measured`) are used only for
   snapping while dragging.
4. **Measured sizes reach Dash only indirectly:** after React Flow measures,
   the whole `nodes` array, measurements included, is sent back with
   `setProps({ nodes })`, guarded by comparing JSON serializations.
5. **Every change re-renders everything:** a change to the `nodes` prop is
   detected by serializing old and new arrays to JSON, then the whole array is
   replaced (`setNodes(props.nodes)`). Node components are memoized, but every
   node arrives as a new object, so none are skipped.
6. **Handles carry no labels:** positions and styles only.
7. **No partial updates of its own.** Dash's `Patch` shrinks the message, but
   the component still replaces and re-renders the whole graph.
8. **React 19:** built and tested against React 18.2; four function components
   set `defaultProps`, which React 19 ignores for function components; label
   rendering relies on Dash's internal APIs. (React 19 matters little here:
   arakni has no feature needing Mantine Components 3.)

## Decision

**Build a focused component wrapping React Flow directly, in its own package
and repository, after proving browser tests in CI.** In detail:

- **Not by extending dash-flows:** each of arakni's top needs would mean
  rewriting a core part of it (its layout hook, its type maps, its
  synchronization), not adding to it. Its source remains a useful, MIT-licensed
  reference for React Flow 12 inside Dash.
- **Not inside sifti:** a React component needs a JavaScript toolchain (Node, a
  bundler, Dash's component generator, a compiled bundle shipped in the wheel).
  sifti is pure Python, and an extra (`sifti[flow]`) can't make the bundle
  optional, since extras can't add or remove files. So: **a separate package,
  `sifti-flow`** (working name), depending on sifti for its theme and colors.
- **Browser tests first, as a precondition.** Recent interface bugs (an
  invisible badge, `TextInput`'s unsupported `type`, a ring's number wrapping)
  all passed their tests and failed in a browser. A component of this size
  can't be developed that way. If SIFT's CI can't run a headless browser, the
  case for owning JavaScript weakens considerably: stay with dash-flows and
  take the improvements in step 2.
- **dash-flows stays in arakni** until the new component reaches parity.

## The plan

Each step lists what "done" means. Steps 1 to 3 are independent and cheap.

### Step 1: browser tests for sifti (start here)

Dash's own testing tools (`dash[testing]`) drive a real headless browser from
pytest. Add a small set of tests rendering sifti's components and checking
what's on screen: a ring's number on one line, a chat entry's reasoning
section opening, an input accepting its props, a notification appearing. This
needs no JavaScript build and pays off for sifti immediately.

**Done when:** the browser tests run in sifti's CI on every push (a separate CI
job, with Chrome or Chromium and its driver in the image), and would have
caught the three bugs above. **This answers the biggest open question.**

### Step 2: arakni-side improvements within dash-flows

- **Two-pass layout on measured sizes, cached by content:** after a first
  render, read each node's `measured` width and height from the `nodes` sent
  back to Dash (finding 4), lay out in Python with real sizes, and resend
  positions. Cache sizes by a card's content, so updates that change no card's
  size (recoloring after an appraisal, selection, fading) need no second pass.
  Costs: a visible jump on first drawing, and a second `fitView`.
- Keep positioned elements off the clipped content area (the badge's `::after`
  on the node wrapper is the right pattern), and plain elements in labels.

**Done when:** arakni no longer uses per-character width estimates for cards
already drawn.

### Step 3: ask the dash-flows maintainer

A short issue describing three features (node types registered from Python,
ELK on measured sizes, partial updates), offering this analysis. Cheap
evidence: if welcomed on a useful timeline, revisit the decision.

### Step 4: the component (only once step 1 works in CI)

Browser tests are written alongside the component from its first line.

- **4a. Skeleton:** the `sifti-flow` repository, set up as sifti, remmi, and
  psymon are (`poe check`, release tasks, changelog), plus the JavaScript
  build (Dash's component generator, a bundler), CI building the bundle and
  running browser tests. Built for React 18 and 19. One component rendering
  plain nodes and edges, with the canvas basics and the four events.
- **4b. Cards, ports, and layout:** the card node type (named slots, ports as
  data, count badge, color and strength), ELK layout in the browser after
  React Flow has measured the nodes, with Python sending structure only.
- **4c. Scale:** partial updates and memoized rendering, measured against
  400+ nodes (see design notes).
- **4d. Parity:** containers (ELK compound nodes), icon nodes, port nodes, edge
  states (labels, markers, dashed, faded, cased), client-side neighbor
  highlighting.
- **4e. Switch arakni over:** its adapter sends structure to `sifti-flow`
  instead of geometry to dash-flows; then dash-flows is retired.

## Design notes for step 4

- **Python sends structure; the browser owns geometry.** Nodes carry type,
  slots, ports, group membership, color and strength; never positions or
  sizes (except as optional hints). Layout runs after React Flow's first
  measurement, and again only when a node's measured size changes.
- **Updates keep identity.** Don't compare whole arrays by serializing them, and
  don't replace the whole node array: map incoming nodes by id, and keep the
  existing node object when its data hasn't changed, so memoized node
  components can skip re-rendering. Worth verifying early: whether Dash's
  `Patch`, applied in the browser, keeps untouched parts of a prop as the same
  objects (structural sharing), which would make partial updates nearly free.
- **Labels without Dash internals.** Card slots are data (text, chips, badges,
  rows), rendered by the card component itself, not Dash component trees
  rebuilt by hand.
- **Interaction configured from Python, run in the browser:** e.g.
  `highlight={"on": ["hover", "select"], "neighbors": True, "restore_faded":
  True}`.
- **Colors from sifti:** `sifti.theme.color_at` and the theme, so cards match
  sifti's other components in light and dark modes.
- **No `defaultProps` on function components** (React 19).

## Open questions

1. **Can SIFT's environment build and test JavaScript?** Node and a bundler,
   plus a headless browser in CI. Step 1 tests the second half cheaply. Note:
   the development sandbox used for sifti work has no network access, so it can
   write JavaScript but not install packages, compile, or run a browser; builds
   and browser checks happen on the SIFT side.
2. **Licensing:** React Flow is MIT; elkjs is under the Eclipse Public License
   2.0, which some organizations review separately. dash-flows already bundles
   elkjs, so arakni likely ships it today. If EPL-2.0 is a blocker, dagre (MIT)
   is a layered-layout alternative, but ELK handles ports and compound nodes
   (containers) much better, so switch only if necessary.
3. **Naming:** `sifti-flow` is a working name.

## Picking this up

To resume, gather:

- This document, and sifti's current repository.
- **For step 2 or 4:** arakni's `adapter.py`, `flow.py`, `arakni.css`, and
  `dash-flows-pain-points.md`, from the arakni project.
- **For step 4:** dash-flows' source (1.3.0 or later) as a reference.
- **Before step 4:** the answers to open questions 1 and 2.
