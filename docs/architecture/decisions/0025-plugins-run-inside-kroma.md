# 0025. Plugins can run inside Kroma

**Status:** Accepted · **Date:** 2026-12
**Affects:** `app/plugins/`, `app/main.py`, `app/bootstrap.py`, `gui/`
**Amends:** [0015](0015-online-features-are-out-of-process-plugins.md) — a plugin may now
have a part inside Kroma beside its own process ·
[0017](0017-kroma-ships-one-interface.md) — Kroma still ships one interface, and a plugin
can put its own files in the place of some of it

---

## Context

Since [ADR 0015](0015-online-features-are-out-of-process-plugins.md) a plugin is a
separate program that answers questions: where a song can be found, what it is called,
what its cover looks like. Kroma draws everything around the answers. That suits
downloading and looking things up. It suits nothing else: every idea that does not fit
one of the questions needs a new question in Kroma first.

The ideas that did not fit were ordinary ones. Lyrics that light up letter by letter, an
equaliser, a puppet on the player that moves to the beat. Each would have needed its own
slot, and the next idea another. The aim became plugins that can do what Kroma did not
see coming.

---

## Decision

**A plugin can run inside Kroma. It may add to, change or hide any part of the interface,
and go around any Python function. It cannot delete anything: the original always stays
underneath, and is back when the plugin is off.**

- **Interface files.** A file in a plugin's `interface/` folder is used in place of the
  one at the same path in `gui/`. It can build on what it replaces through `@kroma/`, so
  two plugins can change the same file. A Qt URL interceptor does this, and there is none
  unless a plugin needs it.
- **Functions.** The manifest names a function and the plugin's own to put around it. That
  happens before the services are built, since a signal connected earlier keeps calling
  the original.
- **Pages and commands.** A plugin can add pages of its own, hide Kroma's from the sidebar,
  and add commands to a song's menu. The manifest names them, so nothing of Kroma's has to
  be replaced for it.
- **The `kroma` object** is what a plugin's code is given: its settings, events, its own
  background process, and Kroma's services.
- **The background process stays**, for slow work, for programs and for packages Kroma does
  not ship. A plugin can have either part, or both.
- **Kroma works out for itself what needs a restart**, from the files and the functions a
  plugin names. The plugin is not asked.
- **Only the way in is promised**: the manifest, the `kroma` object, `@kroma/` and the
  rows. Kroma's functions and files stay free to change. A plugin that names one that is
  gone is not loaded, and Settings says which.

How it works is in [plugins](../03-components/plugins.md#inside-kroma), and how to write one in the
[Plugin API](../../PLUGIN_API.md).

---

## Consequences

**A bad plugin can take Kroma down with it.** This is what ADR 0015 avoided. Errors are
caught, and a plugin that keeps making them is switched off. Its files are compiled before
the window loads. A crash or a freeze cannot be caught, so Kroma notes which plugins it is
starting, and leaves them out if the last launch never finished.

**An update of Kroma can break a plugin.** Renaming a file or a function does it. The
plugin is left out with the reason, and Kroma starts. There is no list of names that must
stay, because it would be a promise about all of Kroma.

**Nothing in Kroma is prepared for plugins.** There are no slots to keep, and a function or
a page does not know that a plugin is around it.

**Some changes wait for a restart.** Qt loads a file once, and signals keep the function
they were connected to. A plugin that only listens to events goes on and off at once.

**The Plugins tab and the consent dialog cannot be replaced**, and nor can anything in
`app/plugins/`, so the switch stays within reach. That is a guard rail and not security.

**The trust asked for is the same.** A plugin always had the user's permissions. What is new
is that it can reach the library without going through Kroma's rules.

---

## Alternatives considered

**More slots.** Safest, and the design ADR 0015 pointed at. Each one is a guess at what
somebody will want, and has to be kept once a plugin uses it.

**C++ plugins only.** Hard to read back and as fast as can be. Each would have to be built
for every platform and every Qt, and the plugins that exist would be rewritten.

**Letting plugins remove things for good.** It would save nothing. A plugin that hides a
page has the same effect, and can be turned off again.

---

## See also

- [Plugin API](../../PLUGIN_API.md) — writing one
- [plugins](../03-components/plugins.md) — how Kroma loads and contains them
