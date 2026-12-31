# Components

sifti's Dash components: panels and their layouts, Mantine controls, and chat.

## Layout and controls

**Sections and properties:** a `Panel` with a `title` (and `description`) is a
section, in pages, sidebars, and dialogs alike; `PropVals` lists properties,
each a muted label with its value (text as small chips, components as they are):

```python
Panel(
    PropVals({"Model": model, "Tools": tool_names, "Status": badge}, layout="list"),
    title="Settings",
    size="sm",
)
```

`layout="inline"` wraps properties side by side, divided by thin rules;
`"stacked"` puts labels and values in two aligned columns; `"list"` puts each
label above its value, one per row, for narrow sidebars. `PropVal(label,
value)` is one of them, for placing by hand.

**Code:** `CodeView(code, language)` shows code with syntax highlighting (json,
xml, python, markdown, and the rest highlight.js knows), scrolling past
`max_height` (400 pixels by default; `None` for no limit), with a Copy button,
fixed in the corner as the code scrolls, that copies `code` exactly as given,
never a rendering of it. Its highlighting follows the page's light or dark
theme. To show other code from a callback, return a new `CodeView` into its
container.

```python
CodeView(json.dumps(request, indent=2), "json", max_height=320)
```

**Folding:** `collapsible=True` folds a panel under its title row, which
toggles it (with the keyboard too). Its chevron's turn follows its side, as
the two common conventions have it: `chevron_position="left"` (the default)
is a disclosure triangle before the title, pointing right when closed and
down when open, like tree views and the browser's own `<details>`;
`"right"` is an accordion's, after the title, down when closed and up when
open, like Mantine's Accordion. Use one side throughout a screen. `expanded`
is how it starts; collapsed, only the title row shows, or with
`collapsed_layout="full"` its description too. Give it an `id` and the
reader's choice survives redraws for the tab's session, so a live log's
entries stay as the reader left them while the log refreshes. A `title` can be
components, laid out as one row:

```python
Panel(code_box, title="Workflow code", collapsible=True, expanded=False)
Panel(
    entry_details,
    title=[html.Span(stamp), html.B(name), html.Span(summary)],
    collapsible=True,
    expanded=False,
    id={"type": "log-entry", "index": number},  # remembered across redraws
)
```

**Rows and stacks:** any `Panel` can lay its children out as a flex row or
column, with the panel's title, frame, and spacing around them:

```python
Panel(children, arrange="row", spacing="lg")      # FlexRow
Panel(children, arrange="stack", spacing="sm")    # FlexStack
Panel(children, arrange="row", wrap=True, align_items="center", justify="space-between")
```

`spacing` is the gap between children ("xs" to "xl", pixels, or CSS); `gap`
stays the space below the title. Rows don't wrap unless `wrap=True`.

`size="xs"` to `"xl"` scales a panel's title and description together, on
Mantine's scale for an InputWrapper's label and description (xs: 12 and 10
pixels, up to xl: 20 and 18), so panels beside Mantine inputs of the same size
match them. Without it, titles take the theme's heading size.

**Showing and hiding:** `display=` sets a panel's CSS display ("block",
"none", "flex", ...) when it's built. To hide a panel while keeping its content
(and the state in it) for callbacks, use `hidden=True`, and toggle it from a
callback with `Output(panel_id, "hidden")`, returning True or False. That
changes nothing else, whereas `Output(panel_id, "style")` would replace the
panel's whole style (margins, size, padding). Hidden always wins, even over a
panel's own `display`. Panels carry the class `sifti-panel`, alongside any
`className` you give them.

**Floating panels:** `affix=True` (or a dict of options) floats a panel over the
page, opened and closed by a button pinned to a corner (Mantine's Affix and
Popover; needs `sifti[mantine]`). Every sifti component built on `Panel` (and a domain library's)
takes it too, so a chat can float as one piece:

```python
Panel(
    [ChatHistory("chat", h=400), ChatInput("inquiry", actions)],
    affix={"label": "Chat", "icon": "tabler:messages", "w": 520},
)
```

Options: `label`, `icon`, `color`, `variant` (the button); `opened` (open at
first; default True); `position` (the button's corner, CSS offsets; default
`{"bottom": 20, "left": 20}`); `side` (where the panel opens from the button;
default "right"); `w` (the floating panel's width); `id` (the popover's, for
`Output(id, "opened")`); `z_index`. The panel stays mounted while closed, so
callbacks and its contents survive; it stays open while the user works
elsewhere on the page, and closes on Escape.

**Mantine controls** (`sifti.mantine`, `pip install 'sifti[mantine]'`):

- `Icon("tabler:info-circle", width=16)`: an Iconify icon, without importing
  dash-iconify yourself.
- `Nuggets(id, data, ...)`: small chips, one per item, with an optional
  checkbox, info icon, and delete icon; an item's `color` fills its chip, and
  its `children` replace its name. Sorted by name unless `sort=False`;
  `checked=` is True, False, or the names to start checked. `info`,
  `checkbox`, and `delete` are the group's defaults; an item's own `"info"`,
  `"checkbox"`, or `"delete"` key overrides them for that nugget.

Each nugget piece's id is `{"type": id, "index": position, "name": name,
"piece": "check" | "info" | "delete"}`, and each chip's own the same with
`"piece": "nugget"`, so every nugget is findable whatever pieces it has; names
are encoded like `next_id`'s. With `State(nugget_pattern(id, "nugget"), "id")`
in a callback, `nugget_names(id)` lists every nugget, in display order. In
callbacks:

```python
from sifti.mantine import checked_nuggets, clicked_nugget, nugget_pattern

@callback(
    Output("results", "children"),
    Input(nugget_pattern("topic_nugget", "delete"), "n_clicks"),
    State(nugget_pattern("topic_nugget", "check"), "checked"),
)
def topics_changed(clicks, checks):
    removed = clicked_nugget("topic_nugget")  # a name, or None
    chosen = checked_nuggets("topic_nugget")  # names checked now, decoded
    ...
```

`clicked_nugget` returns None when nothing was actually clicked, as when
Dash fires while nuggets are first drawn. For anything else in the callback
context, `context_entries(type=..., piece=...)` (`sifti.dash`) gives
matching inputs and states as `{id, property, value}` dicts.

### Date range sliders

A range slider over dates (`sifti.date_slider`), the same wherever an app
uses one: values in seconds since 1970, the thumbs showing their dates as
they're dragged, five m/d/y marks (UTC). It always drags
(`updatemode="drag"`: dash-mantine-components' "mouseup" leaves the thumbs
still until the pointer is let go). A callback reading the range when
something else is pressed takes its `value` as State; one redrawing
something slow listens to its released holder, written once the drag, a
click on the track, or the arrow keys are let go, and only when the range
changed (sifti.js; no request while it's dragged).

```python
from sifti.date_slider import (
    RELEASED,
    DateRangeSlider,
    date_slider_id,
    released_id,
    released_value,
)

DateRangeSlider("drift", low, high, step=86_400, minRange=86_400)

@callback(Output("chart", "children"), Input(released_id("drift"), RELEASED))
def redraw(released):
    span = released_value(released)  # [low, high], or None
    ...
```

A callback setting the slider (`date_slider_id(name)`'s `value`) sets the
released holder too (`released_text(value)`), so the two agree.

## Chat

Compact message cards and a history to hold them (`sifti.mantine`):

```python
from sifti.mantine import ChatEntry, ChatHistory, ChatSpeaker, Icon, append_chat

YOU = ChatSpeaker(name="you", align="right")
CLAUDE = ChatSpeaker(name="Claude", color="#7c3aed", subtitle="assistant")

layout = ChatHistory("chat", [ChatEntry("How can I help?", speaker=CLAUDE)], h=500)


@callback(Output("chat", "children"), Input("send", "n_clicks"), State("prompt", "value"))
def sent(clicks, prompt):
    reply = ask_the_model(prompt)
    return append_chat(  # only the new entries travel, not the conversation
        ChatEntry(prompt, speaker=YOU),
        ChatEntry(reply, speaker=CLAUDE, actions=[Icon("tabler:copy")]),
    )
```

- **`ChatSpeaker`** holds one participant's look: name, avatar image (initials
  without one), color (the header's tint and name), side, and subtitle.
- **`user_speaker(user, color=...)`** is the person's speaker, from a
  `sifti.users.User` (default: the current user): their name and avatar
  image, on the right. With no user, "You", translated. See **The user's
  menu**.
- **`ChatEntry(content, speaker=...)`**: Markdown (or `markdown=False` for text
  as written, or components). `subtitle=` overrides the speaker's for one entry;
  `actions=` sits at the header's right end; `footer=` below the message; `id=`
  for callbacks; other keyword arguments reach the card. `w` is its widest (85%
  by default), on its speaker's side.
  - **`time=`** (a datetime, date, or ISO text) shows at the header's right as
    an HTML `<time>` with the class `sifti-chat-time` (style it there), the
    full date and time on hover. `time_format=`: `"time"` (hour and minute, the
    default), `"datetime"` or `"date"` in the user's locale, a strftime pattern,
    or a function of the datetime. `chat_time(moment, time_format)` makes the
    same element anywhere.
  - **`footer_bleed=True`** lets the footer reach the card's edges and rounded
    corners, with no padding around it (it keeps any padding of its own), for
    tinted footers. Footers carry the class `sifti-chat-footer`.
  - **Code blocks** in the Markdown are framed (a thin border in the theme's
    border color), and a line wider than the entry scrolls inside its
    frame, with a scrollbar that stays visible (macOS would otherwise hide
    it until scrolled). The rules are in `sifti.css`:
    `.sifti-chat-markdown pre` is the frame, and the `code` inside it the
    box that scrolls (Dash's Markdown highlights fenced code with
    highlight.js, which makes it one); an app's CSS can override them.
  - **No content** (`ChatEntry(footer=..., speaker=...)`) means no body: just
    the title bar and the footer, for events like "You approved
    `post_summary`", whose substance is a footer card.
  - **`thinking=`** shows a model's reasoning in a section above the reply,
    closed until opened (`thinking_open=True` opens it), quieter than the
    reply, labeled "Thought for 12 s" with `thinking_seconds=`, else
    "Thinking". It's HTML's own collapsible `<details>`, so opening it needs
    no callback; its classes are `sifti-chat-thinking`, `-label`, and `-text`.
- **`ChatHistory(id, entries, h=...)`**: the id is on the list itself, so
  `Output(id, "children")` with `append_chat(...)` adds entries; `h` scrolls it.
  It keeps the newest entry in view (including a reply growing as it streams
  in) while the reader is at the bottom; scrolling up to reread pauses that,
  and scrolling back down resumes it. `autoscroll="always"` follows
  regardless; `autoscroll=False` never scrolls by itself. This runs in the
  browser (`sifti.js`, served with `sifti.css`), with no callbacks.

### Chat input

```python
from sifti.attachments import attachment_bytes, mark_sent
from sifti.mantine import (
    ChatAction, ChatEntry, ChatInput, append_chat, chat_input_ids, clicked_action,
)

inquiry = ChatInput(
    "inquiry",
    [
        ChatAction("send", "Submit Inquiry", icon="tabler:send", primary=True),
        ChatAction("discuss", "Discuss", icon="tabler:messages"),
    ],
    attach=True,
    accept="image/*,.pdf",
)
ids = chat_input_ids("inquiry")


@callback(
    Output("chat", "children"),
    Output(ids.text, "value"),
    Output(ids.files, "data", allow_duplicate=True),
    Output(ids.tray, "children", allow_duplicate=True),
    Input(ids.actions(), "n_clicks"),
    State(ids.text, "value"),
    State(ids.files, "data"),
    prevent_initial_call=True,
)
def asked(clicks, prompt, files):
    action = clicked_action("inquiry")  # "send" or "discuss", or None
    if action is None or not (prompt or "").strip():
        prevent_update()
    attached = [file for file in files or [] if "error" not in file]
    mark_sent(attached)  # a sent message refers to them: kept if the tray changes
    contents = [(file, attachment_bytes(file)) for file in attached]
    reply = ask_the_model(prompt, contents, mode=action)
    sent = ChatEntry(prompt, speaker=YOU, attachments=attached)  # shown with it
    # The new entries; then an empty text box, files, and tray.
    return append_chat(sent, ChatEntry(reply, speaker=CLAUDE)), "", [], []
```

- **`ChatAction(key, label, icon=, color=, variant=, primary=)`**: one button;
  without a label, a compact icon button. Ctrl+Enter (⌘+Enter) presses the
  primary one; plain Enter adds a line.
- **`actions_layout`**: `"side"` (a column beside the text box), `"below"` (a
  row beneath it), `"group"` (joined as one button group beneath it, for
  actions that are alternatives, like Discuss, Propose, Revise, and Stop), or
  `"auto"` (beside for up to two actions, below for more). Every layout keeps
  each action's id, color, variant, and icon, and Ctrl+Enter (⌘+Enter) still
  presses the primary action. In a group, an icon-only action joins as a
  button, and the attachment paperclip stays outside the group, to its left.
- **`actions_justify`**: where the actions sit beneath the text box, in the
  `"below"` and `"group"` layouts: `"start"`, `"center"`, or `"end"` (the
  default). With `attach=True`, the paperclip sits at the left either way.
- **`attach=True`** adds a paperclip; attached files show as removable chips
  in a tray. sifti manages them itself (a callback it registers when
  `sifti.mantine` is imported); your callback reads `State(ids.files, "data")`
  and clears the files and tray after sending, as above. See "Attachments".
- **Ids** come from `chat_input_ids(name)`: `text`, `files`, `upload`, `tray`,
  `action(key)`, and `actions()` for all of them at once.

### Attachments

Files stay on the server; the browser holds small, signed records. On
upload, each file is written to an attachment store, keyed by its SHA-256,
and the chat input's files become:

```python
{"id": "ni:///sha-256;...", "name": "report.pdf", "size": 48213,
 "type": "application/pdf", "sig": "...", "preview": "data:image/png;..."}
# "preview": images only (a small PNG, made with Pillow, which the mantine
# extra brings; without it, cards show an icon for the file's type)
```

so a file crosses the network once, when uploaded, not with every callback.

| Function (`sifti.attachments`) | What it does |
|---|---|
| `attachment_bytes(record)` | the file's bytes, after checking the record's signature |
| `mark_sent(records)` | keep these files: a sent message refers to them |
| `discard(record)` | delete the file, unless a sent message refers to it |
| `configure_attachments(store=, secret_key=, max_size=, scope=)` | where files go, and how records are signed |
| `FolderStore(folder, expire_after=86400)` | the default store: files in a folder |
| `digest(data)` | bytes' id, `ni:///sha-256;...` (RFC 6920) |

- **Records are signed** with the server's secret key, since they come back
  from the browser: `attachment_bytes` refuses anything unsigned or altered,
  so a file can't be read by guessing or copying its hash. For per-user
  isolation, give a **scope**, a function naming whose attachments these are
  (`configure_attachments(scope=lambda: current_user_id())`): a record then
  verifies only in the scope it was signed for, so one copied from someone
  else's page is refused.
- **The size limit is enforced on the server** (`max_size`, default 25 MB per
  file), whatever the browser allowed. A file over it, or unreadable, is
  stored nowhere and shows in the tray in red, saying why; such entries carry
  an `"error"` and no `"id"`, so filter them out before sending (as above).
- **Removing a file from the tray deletes it,** unless a sent message refers
  to it (`mark_sent`); an upload replacing a file of the same name does too.
- **Files expire** a day after their last use in the default `FolderStore`
  (`expire_after`, in seconds), sent or not: for keeping attachments longer,
  configure a store of your own. Expired files make `attachment_bytes` raise
  `AttachmentError` ("no longer stored").
- **`sifti.server` sets this up:** `mount_dash` uses a `FolderStore` under
  `cache_dir` and the server's secret key (`attachment_store=` and
  `attachment_max_size=` change that).
- **Background callbacks** run in other processes, which find the default
  store's folder and the key in the environment (`SIFTI_ATTACHMENTS_DIR`,
  `SIFTI_ATTACHMENTS_KEY`), set when it's configured. A store of your own must
  be configured in those processes too.
- **Any store** provides `put(data) -> id`, `get(id) -> bytes`, `delete(id)`,
  `keep(id)`, and `kept(id)` (the `AttachmentStore` protocol), so an app's own
  content-addressed store fits directly.
- **`ChatEntry(..., attachments=records)`** shows what a message carried, as
  small cards (name, size, type, and a thumbnail for images);
  `attachment_cards(records)` makes the same cards for use elsewhere.

## Grids

Tables of rows to sort, search, filter, and select (`sifti.grid`; needs
`sifti[grid]`, which brings Dash AG Grid).

```python
from sifti.grid import Grid, label_column, number_column, text_column

Grid(
    frame,  # a DataFrame, or a list of dicts
    [
        text_column("text", "Claim"),
        label_column("status", "Sweep", width=110),
        number_column("raising", "Raising", at_least_field="partial"),
        number_column("stance", "Stance", format=".0%"),
    ],
    id="claims",
    row_id="claim_id",
    search=True,
    filters=True,
    selection="multiple",
    muted_field="provisional",
    title="Claims",
)
```

- **Columns:** `text_column` wraps its text and takes the spare width;
  `label_column` holds short labels on one line; `number_column` right-aligns,
  sorts as numbers, and formats with a d3-format specifier (`","` counts,
  `".2f"`, `".0%"`), showing `None` blank. `at_least_field` names a field
  that, when true, marks a value as a lower bound ("≥ 42"). Other keywords
  are AG Grid column options, as they are.
- **A found row:** `Grid(found_field="found")` bands each row whose
  `found` field is true, in the theme's primary color: the row a page found
  for the person. `reveal_row(grid_id, row_id, stamp)` is what to hand a
  clientside callback (`ClientsideFunction("sifti", "reveal")`) to show it:
  the grid's search and filters cleared, the row scrolled to the middle
  (waited for, if the grid's still drawing) and flashed.
- **A link per row:** `text_column("text", href_field="href")` makes each
  row's text a link to the address in its `href` field (a path or an
  http(s) URL; plain text where there's none); `linked(column, "href")`
  does it to any column; `new_tab=True` opens each in a new tab, leaving
  the grid's page as it was. Clicking leaves the row's selection alone.
- **A button per row:** `action_column("sweep", action="sweep")` puts a
  button in each row whose `sweep` field holds its label (none where it's
  empty). A click sets the grid's `cellRendererData` (`value`, the action;
  `rowId`, the row's id under `row_id`) for a callback to act on, and leaves
  the row's selection alone. `colors={"Sweep": teal, "Sweep++": orange}`
  draws each label's buttons in its CSS color, on a light tint of it, so
  one column tells its rows apart. The cell takes no focus box.
- **Rows:** a DataFrame or a list of dicts. Missing values (None, NaN, NaT)
  become `None` and dates ISO text, so rows travel as JSON (`grid_rows`).
  `row_id` names the field identifying a row, so a selection survives the
  rows being replaced.
- **Text cells:** rows are `max_lines` lines tall (3.5 by default; the half
  line hints at more), a longer text scrolling within its cell under a thin
  scrollbar. `max_lines=None` sizes each row to its text instead.
- **Search:** `search=True` puts a box above the grid that filters rows on
  every column as you type, ignoring case (AG Grid's quick filter, set in the
  page: no round trip to the server).
- **Filters:** `filters=True` adds a filter row under the headers: text by
  what it contains, ignoring case; numbers by comparisons, picked from a menu.
  Without it, no column offers a filter.
- **Sorting:** click a header (on by default; `sortable=False` turns it off).
- **Selection:** `selection="single"` or `"multiple"` adds checkboxes (for
  multiple, a header box selecting every row the filters leave). Callbacks
  read the grid's `selectedRows`.
- **Muted rows:** `muted_field` names a field that, when true, draws its
  row lighter and in italics: provisional, superseded, to be read with care.
- **Size:** the height fits a page of rows (`table_height`), or `h=`.
  `pagination=True` pages them, `page_size` at a time.
- **Theme:** colors and font come from the theme (dark included), through AG
  Grid's style variables (`grid_style`). `header_fill` colors the header row.
  `grid_options` adds AG Grid options, overriding the grid's own; other
  keywords (`title`, `description`, `papered`, ...) go to the `Panel`, which
  carries the class `sifti-grid`.

## Status lists

Rows each marked by how they stand, the mark colored and standing as the row's
marker (no bullet), with `names` in the text shown as code: a check's results,
what was claimed against what was found, a run's summary (`sifti.status`;
needs only Dash).

```python
from sifti.status import StatusItem, StatusList, register_status

StatusList([
    StatusItem("certified: the payback is computed", "passed"),
    StatusItem("`production_kwh`: its unit isn't kWh", "failed", detail="found MWh"),
    StatusItem("value: 9,100 kWh/year"),         # neutral: what something is
])
StatusList.from_lines(["✓ done", "✗ `x`: failed", "· note"])   # marked lines

Panel(StatusList(items, empty="Nothing to check."), title="Checks")
```

- **Statuses:** `passed` (✓), `failed` (✗), and `neutral` (·, for what
  something is rather than how it went). `register_status(name, mark=,
  color=, label=)` adds one, or changes one, for the whole app:
  `register_status("warning", mark="!", color="var(--mantine-color-orange-6)")`.
  Built-in statuses take their colors from sifti.css, following Mantine's
  light and dark themes; a registered color is applied to the mark directly.
  A named color (`sifti.named_colors`) follows them too:
  `register_status("running", mark="●", color=color_variable("running"))`.
- **Rows:** `StatusItem(text, status="neutral", detail=None)`. Text in
  backticks becomes code, without the backticks (an unpaired backtick stays
  text); text can also be a component. A `detail` follows the text, dimmed.
- **Empty:** `StatusList([])` is `None`, drawing nothing (a `Panel` around it
  shows just its title); `empty="..."` says something instead.
- **Layout:** the mark sits apart, so a long row wraps under its text, and rows
  align on their first line. Marks are labeled with their status for screen
  readers. Other keyword arguments (`id`, `style`) reach the list; classes
  are `sifti-status-list`, `-row`, `-mark`, `-text`, `-detail`, and
  `sifti-status-{status}`.
- **`with_code(text)`** is the backtick rule on its own: text and code
  elements, for drawing elsewhere.

## Markdown and math

sifti draws Markdown with its own `Markdown` (`sifti.dash`): Dash's
`dcc.Markdown`, plus math and a safety net for amounts of money. sifti's chat
uses it for each entry's message and reasoning; apps can use it anywhere.

```python
from sifti.dash import Markdown, configure_markdown

configure_markdown(math=True, escape_currency=True)  # once, at startup

Markdown("Payback: $$\\frac{C - R}{V - M}$$, with C at $21,000.")
ChatEntry(reply, speaker=ARCHITECT, math=True)        # or per entry
```

- **Math** (`math=True`) renders LaTeX through MathJax: `$...$` inline,
  `$$...$$` displayed. Off unless asked, per call or app-wide.
- **The dollar-sign hazard:** with math on, `$...$` is inline math, so a reply
  mentioning two amounts ("$21,000 ... $5,000") would have its dollar signs
  paired into one garbled formula. Writers can escape them (`\$21,000`), and
  `escape_currency=True` does it for them: each `$` directly before a digit is
  escaped, except one already escaped, or inside code (fenced blocks, inline
  spans) or displayed math (`$$...$$`). It's a separate switch because it can
  misfire on inline math that starts with a digit (`$2x + 1$` would show as
  text); an app whose text has money and no such math should turn it on.
- **Defaults:** `configure_markdown(math=..., escape_currency=...)` sets both
  app-wide; `None` in any call means the app's default. Set them before
  building layouts. See [APP-SETUP.md](APP-SETUP.md).
- **Streaming:** math is a property of the entry's Markdown, set when the
  pending entry is created (`ChatEntry(..., id=..., pending=True, math=True)`),
  so `stream_reply` needs only `escape_currency` (applied to what it shows,
  never to the `StreamedReply` it returns). A formula arriving mid-stream shows
  as raw text until its closing `$$` arrives, then renders.
- **`escape_currency(text)`** is the safety net on its own, for text drawn
  elsewhere. Never apply it to text that must stay verbatim (quotations checked
  against their sources, say).
- **`CodeView` never renders math:** in code, `$` is a dollar sign.

## Score rings

A ring filled to a 0-to-1 value, in a scale's color at that value, the rest in
a quiet gray: 0.1 is a sliver, 0.5 half, 1 a full circle. Light (no Plotly),
so dozens fit on a page, in tables and cards.

```python
from sifti.mantine import ConfidenceRing, ScoreRing
from sifti.theme import COLORBLIND_SAFE_SCALE

ScoreRing(0.73)                                   # "73%", on a blue scale
ConfidenceRing(0.73)                              # "Moderately high", red to green,
                                                  # "Confidence: 73% (Moderately high)" on hover
ConfidenceRing(0.73, scale=COLORBLIND_SAFE_SCALE) # readable for everyone
```

**Three densities,** by `label`, with the number in the form `number` says:

```python
ConfidenceRing(0.73, label="number", number="plain", size=32)  # a bold "73"
ConfidenceRing(0.73, label="both", size=96)    # "73%", "Moderately high" beneath
ConfidenceRing(0.73, label="full", size=160)   # "Confidence", "73%", "Moderately high"
```

Every line is fitted to the room inside its ring, and numbers never break
across lines; for the tightest spaces, `number="plain"` drops the "%". The
middle form leaves out the name, for rings under a title that already
says it. The number is always the largest, boldest line; the band and the name
are set lighter, and every line scales with the ring, never below a legible
size. `number`: `"percent"` (73%), `"plain"` (73, no "%"), or `"value"` (0.73).
The tooltip always gives the exact percent and band.

```python
ScoreRing(
    value,                 # 0 to 1 (clipped); None: an empty ring, labeled "–"
    *,
    scale=None,            # (position, color) stops; default DEFAULT_SCALE
    label="number",        # "number", "band", "both", "full", None, text,
                           # a component, or a function of the value
    number="percent",      # "percent" (73%), "plain" (73), or "value" (0.73)
    bands=None,            # for "band", "both", "full": (upper bound, name) pairs
    decimals=None,         # default 0, or 2 for "value"
    size=80,               # pixels
    thickness=None,        # pixels; default a tenth of size (at least 3)
    round_caps=True,
    empty_color=None,      # the unfilled part; default: the theme's grid gray
    tooltip=None,          # text, or True: "Score: 73%" (with name=, "Coverage: 73%")
    name=None,
    **props,               # id, and anything Mantine's RingProgress takes
)
ConfidenceRing(value, *, scale=CONFIDENCE_SCALE, bands=CONFIDENCE_BANDS,
               label="band", tooltip=True, name="Confidence", **options)
LikelihoodRing(value, *, terms="chance", scale=CONFIDENCE_SCALE,
               label="band", tooltip=True, name="Likelihood", **options)
```

**Confidence and likelihood follow ICD 203** (Analytic Standards), which
treats them as different judgments:

- **Confidence** (in a judgment's basis: its logic, evidence, and sources) is
  labeled with the directive's levels, **Low, Moderate, High**
  (`CONFIDENCE_BANDS`, also `ICD203_CONFIDENCE_BANDS`). Confidence stays
  continuous underneath, and its 0-100 readout is available
  (`label="both", number="plain"` shows "73" with "High"). The cutoffs between
  the levels, equal thirds, are **sifti's choice, not doctrine's**: the
  directive names the levels without percentages. `CONFIDENCE_QUINTILES` gives
  sifti's finer steps (Low, Moderately low, Moderate, Moderately high, High).
- **Likelihood** (of an event, or of a hypothesis being true) uses the
  directive's **seven bands at its fixed cutoffs**: 5, 20, 45, 55, 80, and 95%
  (`LIKELIHOOD_TERMS`, `ICD203_LIKELIHOOD_BANDS`), in either row of its terms,
  `terms="chance"` ("Almost no chance", "Very unlikely", "Unlikely", "Roughly
  even chance", "Likely", "Very likely", "Almost certain") or
  `terms="probability"` ("Remote", "Highly improbable", "Improbable",
  "Roughly even odds", "Probable", "Highly probable", "Nearly certain"). The
  directive asks products not to mix the rows.
- **One color scale for both:** `CONFIDENCE_SCALE`, so a refuted hypothesis
  sits in red, roughly even chance at the amber middle, and a supported one in
  green, as low and high confidence do.
- **The directive's sentence rule** (no confidence level and degree of
  likelihood in one sentence) is for the text an app writes, which sifti
  doesn't: keep the two rings, and their words, apart.

Bands include their lower bound (0.05 is "Very unlikely"; two thirds is
"High"), and their names are translated. `band_of(value, bands)` gives a
value's band name, for use elsewhere (with `CONFIDENCE_BANDS` by default).
- **A tiny value stays visible:** anything above 0 draws at least a sliver
  (its label still tells the true value), so "almost none" and "none" don't
  look the same.
- **Scales** (`sifti.theme`): `DEFAULT_SCALE` (light to deep blue, for scores
  with no good or bad end), `CONFIDENCE_SCALE` (crimson, staying red until
  0.25, then through orange to amber at 0.5, green from 0.65, deepening to
  pine), and `COLORBLIND_SAFE_SCALE` (orange, sand, blue). Red and green look alike with
  the most common color blindness, about one man in twelve; the labels keep a
  ring readable regardless, and the safe scale makes the colors readable too.
  Any list of `(position, color)` stops is a scale.
- **`color_at(value, scale)`** gives the color itself, to color other things
  to match (a table cell, a badge). It blends in OKLab, a perceptual color
  space, so steps look even, and midway between red and green is a clean
  yellow rather than plain RGB mixing's olive.

## App shells

A bar across the top of the page, and sheets that open from it, or from
anywhere (`sifti.shell`):

```python
import dash_mantine_components as dmc
from sifti.i18n import tr
from sifti.mantine import UserMenu
from sifti.shell import AppBar, AppPage, BarLinks, BarMenu, Sheet, Sheets, menu_group

sheets = Sheets(
    [
        Sheet("chat", tr("Chat"), chat_view(), kind="dock", side="left"),
        Sheet("lexicon", tr("Lexicon"), lexicon_editor(), kind="drawer"),
        Sheet("theme", tr("Theme"), theme_picker(), kind="modal"),
        Sheet("notes", tr("Notes"), notes_view(), kind="window"),
    ],
    opened=["chat"],
)


def layout():  # a layout function: each page load gets its own user
    file_menu = BarMenu(
        tr("File"),
        [
            dmc.MenuItem(tr("New"), id="new", n_clicks=0),
            *menu_group(tr("Examples"), example_items(), icon="tabler:bulb"),
        ],
    )
    return AppPage(
        AppBar(
            "MY APP",
            left=[file_menu, BarLinks([(tr("Corpus"), "/"), (tr("Claims"), "/claims")])],
            right=[sheets.buttons(), UserMenu(tone="dark")],
        ),
        sheets.around(main_view()),
    )
```

### The bar

- **`AppPage(bar, content)`** puts the bar on top and the content in the
  rest of the window, in the theme's background, text, and font. Mantine's
  `AppShell` isn't needed (an app using it can put the bar in its header).
- **`AppBar(brand, left, right)`** draws the brand at the left (text, or a
  component; `logo=` an image's address before it; linking to `href=`,
  default `/`, or `None`), then `left`, then `right` at the far end.
  `logo_height=` sizes the logo (26 pixels by default; up to 32 fits the
  bar without making it taller), and `logo_margin_left=` sets the space
  from the bar's left edge to the logo (16 pixels by default; `0` is
  flush).
- **Its tone:** `tone="dark"` (the default) draws it in sifti's dark theme
  on any page; `tone="theme"` follows the page's theme; any registered
  theme's name draws it in that theme (`register_theme`). Mantine's
  segmented controls, text inputs, and selects on the bar take its colors,
  so a view toggle is a plain `dmc.SegmentedControl`.
- **`BarMenu(label, items)`** is a named menu (File, View): its name as a
  button, its items in a dropdown in the bar's colors. `id=` names the
  button.
- **`menu_group(label, items)`** nests items: a submenu, or, on a Mantine
  Components without submenus, a labeled group. It returns a list, to splice
  into a menu (`*menu_group(...)`); `scrolls=True` for a long one.
- **`BarLinks(links)`** links to the app's pages, `(label, href)` or
  `{"label", "href", "icon", "match"}`; the page showing is marked from the
  browser's address, with no callback (`match="partial"` marks it on the
  pages under it too). In a Dash pages app, `BarLinks(page_links())` links
  every registered page, in the order each gives (`register_page(...,
  order=, icon=)`): a feature that's off has no page, so no link
  ([GETTING-STARTED.md](GETTING-STARTED.md#2-pages-and-a-feature-examplespages)).
- **`SideNav(sections)`** links down the side of a page, in sections,
  each `(heading, links)` with links as `BarLinks` takes them; the page
  showing is marked the same way. It scrolls on its own beside the page's
  content (the gallery's navigation is one).
- **`UserMenu(tone="dark")`** styles the user's menu as the bar's.
- **The bar's colors** are CSS variables (`--sifti-bar-bg`, `-text`,
  `-heading`, `-muted`, `-border`, `-control`, `-hover`) set on the bar and
  its menus: `bar_variables(tone)` gives them for anything else, and
  `bar_menu_props(tone)` styles any `dmc.Menu` as the bar's.

### Sheets

A **sheet** is a place something opens, of one of four kinds:

| Kind | Where | Open at once |
|---|---|---|
| `"dock"` | beside the view `around()` wraps, `side="left"` or `"right"`, making room | one per side |
| `"drawer"` | sliding in from a side (`"left"`, `"right"`, `"top"`, `"bottom"`) | one drawer or modal |
| `"modal"` | over the page | one drawer or modal |
| `"window"` | floating; dragged by its header, resized by its corner | any number |

Windows need Mantine Components 3.1 or later (`windows_available()`);
`Sheets` says so if they're asked for on an older one.

- **A group** (`Sheets(sheets, group="sheets")`) keeps what's open in one
  store. `opened=` says what's open when the page opens. A page can hold
  several groups, each named: the app's, and a smaller one around a chart.
- **Opening from anywhere:** `sheets.buttons()` (a button group, for the
  bar) or `sheets.button(name, look="page")` one at a time toggle a sheet;
  `sheets.opener(name, component)` makes any component open one; and any
  callback opens one with `open_sheet(name)` (or `close_sheet`, or
  `open_sheet(name, action="toggle")`), alongside its own outputs.
- **Placing:** `sheets.around(view)` goes on the page once: its docks
  beside `view` (any component, not only the main view), its drawers,
  modals, and windows, which float over the page wherever they're
  declared, and its store.
- **A click toggles:** a dock's button shows its sheet in its dock
  (replacing the other there), or, already showing, closes the dock. An
  open sheet's button is filled in `open_color=` (default SIFT purple); a
  closed one is filled dark on the bar, or Mantine's default button on a
  page (`look=`).
- **Only a real click opens one:** a button re-rendered still showing an
  old click count doesn't.
- **Closed, a sheet stays mounted:** what's in it, typed text and
  callbacks included, survives closing.
- **Reading what's open:** `Input(sheets_store("sheets"), "data")` in a
  callback, with `is_open(data, name)` and `open_sheets(data)`.
- **Sizes:** `size=` a drawer's or modal's size (Mantine's), a window's
  width; `left_width=` and `right_width=` the docks' (the left one widens
  by dragging its corner; `resizable_left=False` stops it). `options=` on a
  `Sheet` reaches its `dmc.Drawer`, `dmc.Modal`, or `dmc.FloatingWindow`.
- **Remembered:** `Sheets(..., remember=True)` keeps which docks each
  person leaves open, and how wide they drag them, in their profile
  (`sifti.profile`), and opens their pages that way next time. Build the
  page in a layout function, so each person sees their own. Drawers,
  modals, and windows always start closed. The two preferences
  (`sifti.sheets.<group>.docks` and `.widths`) show in the profile panel,
  and a reset forgets them. Widths are saved by `sifti.js` when the person
  lets go of a dock's corner.

### Each user's theme

`ThemeChooser()` (`sifti.mantine`) lets each user choose among the
registered themes (`register_theme`; or `ThemeChooser(["light", "dark"])`),
each shown with swatches of its page, panels, headings, and text. A choice
is kept in a cookie and the page reloads, drawn again in it: sifti's
components take their colors from the theme as they're drawn, so a page
changes theme by being drawn again. Put it in a sheet:

```python
Sheet("theme", tr("Theme"), ThemeChooser(), kind="modal")
```

For just a light and a dark theme, `ThemeToggle()` is one button on the
bar: a moon while the page is light, a sun while it's dark, switching to
the other (`ThemeToggle(light="narrow light", dark="amber on black")` for
other pairs). It keeps the choice as the chooser does.

```python
AppBar("myapp", right=[ThemeToggle()])
```

Build the layout in a function (as `mount_dash`'s `layout=lambda: ...`), so
each page load is drawn in its user's theme. `mount_dash` installs what it
needs (`install_theme`): every request, callbacks included, is drawn in its
user's theme, and so is a background callback (from the cookie Dash copies
to it); Mantine's own controls follow the theme's light or dark scheme. In
a callback, `set_user_theme(name)` makes a choice for the user, and
`user_theme_name()` says what they chose.

### sifti's own callbacks

Sheets and chat attachments work through callbacks of sifti's own, which
`mount_dash` installs into every app it makes. An app made with `dash.Dash`
installs them once:

```python
import sifti

app = dash.Dash(__name__)
sifti.install(app)
```

(Dash moves callbacks registered with `dash.callback` into the first app
that starts in a process, so a second app never got them; sifti keeps its
own list, and each app installs it.)

## The user's menu

The app's menu in its header, opened from the user's avatar
(`sifti.mantine.UserMenu`; the user is `sifti.users.current_user()`, set
up by `mount_dash`; see the server guide's "Users"):

```python
import dash_mantine_components as dmc
from sifti.mantine import UserMenu


def header():  # in a layout function: each page load sees its own user
    return UserMenu(
        [
            dmc.MenuItem("Expand all", id="expand-all"),
            dmc.MenuDivider(),
            dmc.MenuItem("Settings", href="/settings"),
        ],
        profile_href="/me",
        avatar_color="dark",
    )
```

- **With a user,** the avatar shows their image, else their initials
  (`avatar_color=`, `avatar_variant=`, default `"filled"`), and the menu
  opens with their name, then a link to their profile (`profile_href=`,
  labeled `profile_label=`, default "Profile"), then the app's items, then
  Sign out. Sections are divided by lines.
- **With no user,** the same items open from a plain menu icon
  (`trigger_icon=`, default `tabler:menu-2`), so an app keeps one menu
  either way.
- **The app's items** are Mantine components as given (`dmc.MenuItem`,
  `dmc.MenuDivider`, `dmc.MenuLabel`), callbacks and all.
- **Sign out** appears when there's a sign-out address: mount_dash's
  `logout_url` setting, or `logout_url=` here (`None` for none). It loads
  the address as a whole page, since a proxy's sign-out isn't a Dash page.
- **Styling:** other keyword arguments reach `dmc.Menu` (`classNames=`,
  `styles=`, `position=`, default `"bottom-end"`), so a dark dropdown is
  `classNames={"dropdown": "my-dark-menu"}`. The trigger carries the class
  `sifti-user-menu-trigger`, and a label for screen readers ("Open the
  menu").
- **Nothing to show** (no user, no items, no Sign out): `None`.
- **Per user:** build it in a layout function or a callback. A layout built
  once, at startup, sees only a fixed user.

## Profiles and pins

What a person keeps between visits (`sifti.profile`; the server guide's
"What `mount_dash` sets up" says where): their preferences, their pins, and
links to the work they opened lately. Each piece here is built in a layout
function or a callback, so each person sees their own.

```python
from sifti.pins import PIN_EVENTS, PinEvents, PinToggle, pin_column, pin_rows
from sifti.profile_panel import ProfilePanel


def statement_card(statement):  # a pin beside a statement's text
    return dmc.Group(
        [
            dmc.Text(statement["text"]),
            PinToggle("statement", statement["id"], title=statement["text"]),
        ],
    )


def statements(rows):  # a grid with a pin column
    return Grid(
        pin_rows(rows, kind="statement"),
        [pin_column("statement", title_field="text"), text_column("text")],
        row_id="id",
    )


def profile_page():  # where UserMenu's profile_href goes
    return ProfilePanel()
```

- **`PinToggle(kind, item, title=)`:** outlined until pinned, filled once it
  is; a click pins or unpins at once, in the browser, with no callback of
  the app's. `title` is kept with the pin, so the person's list of pins
  reads without a lookup. With no profile to pin to, it's hidden (or
  disabled: the settings' `pins_without_profile`).
- **`pin_column(kind, item_field=, title_field=)`:** the same, in a grid's
  first column; `pin_rows` marks the rows already pinned. An unpinned row's
  pin shows while the row is hovered.
- **`PinEvents()`:** to act on a click (redraw a list of pins, say), put
  one in the layout and take its `data` as a callback's Input
  (`Input(PIN_EVENTS, "data")`): once the server has saved a pin, from a
  `PinToggle` or a grid's pin column, it holds `{kind, item, title, on,
  time}`. A pin the server refused writes nothing. `PinEvents(id=...)`
  takes another id, pattern-matching ones too.
- **On the flow canvas:** `sifti.flows.Flow(graph, pins="claim")` offers a
  pin on every node (in a card's title row, at a glyph's lower right);
  save what the person flips in a callback:
  `save_toggled_pin(toggled, "claim", title=...)` on `toggledMark`.
- **`ProfilePanel()`:** tabs of the person's saved preferences (forget some,
  or reset), pins (unpin), and recent work (links; remove, or clear).

## Notifications

Brief messages in a corner of the page (`sifti.notifications`), sent from any
callback:

```python
from sifti.notifications import NotificationCenter, notify, error, success

layout = [NotificationCenter(), ...]  # once; sifti.server's default layout has it


@callback(Output("result", "children"), Input("save", "n_clicks"))
def save(clicks):
    try:
        written = store(...)
    except OSError as problem:
        notify(error(str(problem), title="Not saved"))
        raise PreventUpdate
    notify(success(f"Saved {written} rows."))
    return ...
```

`notify` uses Dash's `set_props`, so a callback needn't declare an output for
it, and background callbacks can notify too. The builders return plain
dictionaries, so `Output("sifti-notifications", "sendNotifications")` with a
list of them works as well.

| | |
|---|---|
| `NotificationCenter(id="sifti-notifications", position="bottom-right", limit=5, **props)` | where notifications appear (one per layout); more than `limit` wait their turn |
| `success`, `info`, `warning`, `error` (`message, **options`) | a notification of that kind |
| `progress(message, id=...)` | a spinner, staying until updated |
| `update(id, message=None, kind=None, **options)` | change one already shown; with `kind=`, that kind's look |
| `notification(message, kind="info", **options)` | any kind, by name |
| `notify(*notifications, container=...)` | show them (a plain string is an info notification) |
| `hide_notifications(*ids)`, `clear_notifications(queued_only=False)` | close by id, or all |
| `register_kind(name, color=, icon=, auto_close=, loading=)` | change a kind, or add one, for the whole app |

**Options** for any notification: `title`, `id` (to update or hide it later;
default, a new one), `color`, `icon` (an Iconify name, a component, or `False`
for none), `auto_close` (milliseconds, or `False` to stay until closed),
`position` (a corner or edge, overriding the center's), `loading`, and anything
else Mantine's notification takes (`withCloseButton`, `radius`, `className`).

**Kinds:** `success` (green, 3 seconds), `info` (blue, 4 seconds), `warning`
(orange, 6 seconds), `error` (red, staying until closed, since errors deserve
reading), and `progress` (a spinner, staying until updated). Options given to
one notification win over its kind; `register_kind` changes the defaults:

```python
register_kind("success", auto_close=2000)                    # quicker, app-wide
register_kind("audit", color="grape", icon="tabler:shield-check")  # a new kind
```

**Long work** can show progress, then its outcome, in the same place:

```python
notify(progress("Exporting 12,000 documents...", id="export"))
...
notify(update("export", "Exported.", kind="success"))
```

Built on Mantine Components' `NotificationContainer` (2.0 and later), which
replaced its older `NotificationProvider` and `Notification` components.

## Progress

A long task's steps and how much of it is done, the same way on every page:
a bar, and a scrolling timeline of steps (when each started, how long it took,
and a loader on the running one).

```python
from sifti.mantine import (
    ProgressPanel,
    progress_log,
    progress_outputs,
    progress_running,
)

ProgressPanel("analysis", title="Progress / Log", log_height=600)  # a Panel

@callback(
    Output("results", "children"),
    Input("run", "n_clicks"),
    background=True,
    progress=progress_outputs("analysis"),  # timeline rows, last ended, bar
    running=progress_running("analysis"),  # after="clear": hidden between runs
)
def run(set_progress, clicks):
    log = progress_log(set_progress)
    log.step(f"Loading {len(documents):,} documents")
    space = claim_space(claims, embeddings, texts, progress=log.part(0.2, 0.9))
    log.finish("Done")
```

**`sifti.progress.ProgressLog`** has no Dash dependency (it works in scripts
and notebooks, with any `on_change`):

- `step(message, fraction=None)` starts a step, ending the one before (its
  duration is kept); `update(fraction)` moves the bar within a step.
- Fractions are absolute, 0 to 1 of the whole, and never move backwards, so a
  repeated or late report can't throw the total off.
- `part(start, end)` gives a sub-task a `progress(message, fraction)` callable
  mapped onto that slice: `cluster` and `claim_space` take one, reporting
  messages like "Clustering 1,234 points (HDBSCAN, leaf)" (capitalized, with
  their numbers, translated).
- `counting(message, start, end)` does the same for batch clients that count
  instead (`progress(done, total)`: agreement, DSR, embeddings, chat batches),
  as one step, with `{total}` in the message filled in:
  `client.score(texts, claims, progress=log.counting("Scoring {total} pairs",
  0.6, 0.9))`.
- `finish(message=None)` ends everything at 100%.
- Updates are throttled (`interval=0.25` seconds), since each is a round trip
  to the browser; new steps and the finish are always sent at once.

`ProgressPanel` takes `Panel`'s options (`title`, `h`, `w`, `affix=`,
`hidden=`, ...), plus `log_height` (the timeline's scrolling height) and
`bar_size`. Its ids come from `progress_ids(name)`. The timeline is plain rows
drawn like Mantine's Timeline (`sifti.css`), not `dmc.Timeline`.

`progress_running(name)` sets nothing by default: the panel keeps a run's
final steps, and the next run's first report replaces them. For a panel hidden
between runs (shown in a chart's place while it draws), use
`progress_running(name, after="clear")`, which empties it as each run starts
and ends. Never put `no_update` as a `running=` entry's last value: Dash writes
it into the page as an object, and the component showing it crashes.

### Pinning the input at the bottom

`ChatHistory(..., h="fill")` takes whatever height its container has left
and scrolls within it, so the input stays at the bottom however long the
conversation grows. The container must be a flex column with a height:

```python
dmc.Stack(
    [
        ChatHistory("chat", h="fill"),  # the rest of the height, scrolling
        ChatInput("inquiry", actions, actions_layout="group", actions_justify="center"),
    ],
    h="100vh",  # or the height of whatever holds the chat
    gap="sm",
)
```

### Streaming replies

A reply shown as it arrives, with a Stop button. Two callbacks: a quick one
puts the user's message and a waiting reply on the page at once, and a
background one streams the model's text into that reply.

```python
from dash import ALL, Input, Output, State, callback, dcc
from sifti.mantine import (
    ChatAction, ChatEntry, ChatHistory, ChatInput, append_chat,
    chat_input_ids, stream_reply,
)

ids = chat_input_ids("inquiry")
layout = [
    ChatHistory("chat", h=500),
    ChatInput(
        "inquiry",
        [
            ChatAction("send", "Send", icon="tabler:send", primary=True),
            ChatAction("stop", "Stop", icon="tabler:player-stop", variant="light"),
        ],
    ),
    dcc.Store(id="request"),
]


@callback(  # 1. at once: the message, and a reply waiting for its text
    Output("chat", "children", allow_duplicate=True),
    Output(ids.text, "value"),
    Output("request", "data"),
    Input(ids.action("send"), "n_clicks"),  # Send only: Stop cancels, below
    State(ids.text, "value"),
    prevent_initial_call=True,
)
def sent(clicks, prompt):
    if not (prompt or "").strip():
        prevent_update()
    reply_id = {"type": "reply", "index": clicks}
    entries = append_chat(
        ChatEntry(prompt, speaker=YOU),
        ChatEntry("", speaker=CLAUDE, id=reply_id, pending=True),
    )
    return entries, "", {"prompt": prompt, "reply_id": reply_id}


@callback(  # 2. in the background: the reply, streamed into its entry
    Output("request", "clear_data"),
    Input("request", "data"),
    background=True,
    cancel=[Input(ids.action("stop"), "n_clicks")],  # Stop ends it midway
    running=[  # while it runs: Stop on, Send off
        (Output(ids.action("send"), "disabled"), True, False),
        (Output(ids.action("stop"), "disabled"), False, True),
    ],
    prevent_initial_call=True,
)
def answered(request):
    if not request:
        prevent_update()
    messages = [{"role": "user", "content": request["prompt"]}]
    reply = stream_reply(request["reply_id"], llm.stream(messages))
    # reply.text: the whole reply, for the conversation's history;
    # reply.details: the stream's closing details (finish reason, token usage).
    return True
```

- **`ChatEntry(..., id=..., pending=True)`** shows a small loader where the
  reply will appear. With an id, the entry's text and loader get ids of their
  own (`chat_part_id(entry_id, "text")`, and `"pending"`), which
  `stream_reply` updates.
- **`stream_reply(entry_id, chunks, interval=0.25)`** takes text pieces as
  strings or `("text", piece)` events, hides the loader when the first
  text arrives, updates the text (as Markdown) at most every `interval`
  seconds, since each update is a round trip to the browser, and always sends
  the whole text at the end. It returns a `StreamedReply`: `.text`,
  `.details` from a closing `("done", details)` event, and `.thinking`.
- **Reasoning streams too:** `("thinking", piece)` events (from a
  thinking model) fill the pending entry's reasoning section as they arrive,
  labeled "Thinking…"; once the reply begins, the label becomes "Thought for
  12 s". The section stays closed unless the reader opens it, so the reply
  reads first.
- **Stop** cancels the background callback; the text shown so far stays on
  the page. (Within the last `interval`, a little more text may have arrived
  than was shown.)
- **The history follows the reply** as it grows (`ChatHistory`'s autoscroll),
  unless the reader has scrolled up to reread.
- Each update resends the text so far, since Markdown only renders whole (a
  table or code block makes sense only complete), which is why updates are
  throttled rather than sent per piece.
