# Documentation conventions

Read this if you are about to **write or change** a document under `docs/`.
If you only want to read the documentation, start at [README.md](README.md).

These rules exist so the set stays checkable. Every one of them is either
enforced by `scripts/check-docs` or is the reason a check can exist at all.

---

## The goal these rules serve

> A new contributor reads the top two levels and understands the shape of the
> application. They then read **one** workflow document and can add a feature to
> that workflow — without having read the other ten.

That second sentence is the demanding one. It is why the workflow documents are
vertical slices with explicit edit points rather than a package-by-package tour,
and why every level-3 and level-4 document ends with **Where to change what**.

---

## Never cite line numbers

Cite the file path and the symbol name:

```
Good:  `own_worker()` in `app/viewmodels/worker_threads.py`
Bad:   `app/viewmodels/worker_threads.py:72`
```

(Shown in a code block rather than inline, because the checker would otherwise
read the second line as a path claim and fail on it — correctly.)

A line number rots silently — the reference still looks right and now points at
something else, and there is no way for a reader or a script to tell a stale one
from a good one. A path or a symbol rots *loudly*: the file is gone, or the
function was renamed, and `scripts/check-docs` says so.

`docs/architecture/DOCS_PLAN.md` cites a few line numbers. It is a scoping
document with a finite life rather than part of the published set, and the
checker skips it for exactly that reason.

## Cite paths and symbols in backticks

The checker recognises two things inside backticks:

- a **path** — anything starting `app/`, `gui/`, `docs/`, `tests/`, `scripts/`,
  `packaging/`, `assets/` or `hooks/`. It must exist on disk.
- a **symbol** — anything of the form `` `name()` `` or `` `Class.method()` ``.
  It must be a `def` or a `class` somewhere in the tree, or a QML file's name.

Symbols belonging to the standard library, Qt, SQLAlchemy or another package cannot be
found by that scan, so they live in `EXTERNAL_SYMBOLS` in `scripts/check-docs`.
Adding an entry there is punching a small hole in the check, so keep the list
short and only add genuinely external names.

Class names without parentheses — `` `TrackQuery` ``, `` `EventBus` `` — are not
checked, because there is no way to tell them apart from ordinary prose in
backticks. Prefer them anyway; they are still the honest way to name a type.

## Every document opens the same way

A one-sentence "read this if you are…", then a prerequisites line linking up to
the parent level:

```markdown
# Play a track

Read this if you are changing what happens between a double-click on a row and
sound coming out.

**Prerequisites:** [Containers](../02-containers.md) ·
[Threading](../cross-cutting/threading.md)
```

That line is the whole navigation story. There is no table of contents to
maintain and no ordering to keep in sync — a reader always knows what they were
supposed to have read first.

## Every L3 and L4 document ends with "Where to change what"

Concrete edit points for the three or four most likely changes against that
component or workflow: which file, which function, and what else has to move
with it. This is the section that makes reading *one* document sufficient, and
it is the section to write last, once the trace is genuinely understood.

## A fact lives in exactly one place

Documents are linked, not nested by duplication. The threading rule is written
once, in `docs/architecture/cross-cutting/threading.md`, and every workflow that
runs a worker links to it. Restating it in six places means six copies to update
and five of them going quietly wrong.

Where a fact is genuinely load-bearing in two documents, state it in one and
summarise it in one sentence in the other, with a link. A summary that has to be
a paragraph is a sign the fact belongs where the paragraph is.

`docs/GUI_API.md` is the extreme case of this rule: it documents the whole
ViewModel↔QML surface and is **never restated**. The architecture set documents
what happens after a call lands and links out for the call itself.

---

## Diagrams

**Mermaid `flowchart` with `subgraph` boundaries, hand-styled to imitate C4
notation.** Not Mermaid's native `C4Context`/`C4Container` blocks — those are
still experimental upstream, offer little layout control, and render
inconsistently on GitHub.

```mermaid
flowchart TB
  subgraph vault["Vault (filesystem)"]
    tracks[("tracks.db<br/><i>SQLite · durable</i>")]
    covers[("covers.db<br/><i>SQLite · disposable cache</i>")]
    guipkg["gui/&lt;name&gt;/<br/><i>QML, loaded at startup</i>"]
  end
  backend["Backend process<br/><i>Python 3.11 + Qt 6</i>"]
  backend --> tracks
  backend --> covers
  backend -.resolves.-> guipkg
```

The rules:

| Rule | Why |
|---|---|
| Every node carries a **name** and an *italic technology or role line* | A box labelled only "Import" tells a reader nothing they did not already guess |
| Solid arrow = a call or a write | |
| Dotted arrow = resolution, discovery, or an optional/absent-tolerant link | The GUI is *resolved*, not called; MPRIS may not be there at all |
| `[( )]` data store · `[ ]` process or component · `([ ])` external system · `subgraph` boundary | The C4 shape vocabulary, in Mermaid's syntax |
| Sequence diagrams mark **thread lanes** explicitly wherever more than one thread is involved | The single most common source of newcomer error in this codebase |

Escape `<` and `>` inside node labels as `&lt;` and `&gt;`. Mermaid renders node
text as HTML and a bare `<name>` disappears.

Diagrams are inline Mermaid, always. No external tooling, no generated images,
no build step — GitHub renders them natively and a diagram that needs a
toolchain is a diagram that stops being updated.

## Prose/diagram balance by level

| Level | Balance |
|---|---|
| L1 Context, L2 Containers | roughly 70% diagram |
| L3 Components | balanced |
| L4 Workflows | roughly 80% prose, with one sequence diagram as the spine |

## Voice

Match the comments already in the codebase. `app/bootstrap.py`, `app/main.py`
and `app/viewmodels/worker_threads.py` explain *why* rather than *what*, at
length, in plain sentences. The documentation should read as continuous with
them rather than as a different register bolted on.

Concretely: prefer the reason over the restatement. "`ArtistService` is
constructed after `TrackService`" is a fact anyone can read off the file.
"…because artist portraits share the content-addressed cover store, and only the
service that owns that store can judge a hash genuinely dead" is the sentence
worth writing down.

---

## Running the checker

```bash
scripts/check-docs           # report, exit 1 on any failure
scripts/check-docs --quiet   # only print failures
```

It needs no arguments and no dependencies beyond the standard library. Run it
before committing a documentation change; it takes well under a second.

The six checks are described in the script's own docstring. Two of them are
worth knowing about when writing:

- **Check 5** fails when a new entry appears in `CONTEXT_PROPERTIES` in
  `app/main.py` and is not mentioned anywhere under
  `docs/architecture/03-components/`. Adding a view model without documenting it
  breaks the build.
- **Check 6** fails when a new event name is emitted through the event bus in
  `app/` and is missing from
  `docs/architecture/cross-cutting/events-and-invalidation.md`. The bus is
  untyped, so that catalogue is the only place the payload of an event is
  written down.

Check 4 is a structural sanity check on Mermaid blocks — diagram type,
`subgraph`/`end` balance, bracket and quote balance — not a full parse. There is
no Mermaid parser available to a standard-library-only script, and pulling one
in would make the docs need a build step, which the diagram rule above exists to
avoid.
