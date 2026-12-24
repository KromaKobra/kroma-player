# 0003. Separation runs in a sidecar interpreter

**Status:** Superseded by [0015](0015-online-features-are-out-of-process-plugins.md) · **Date:** 2025-08
**Affects:** `app/separation/`, `app/settings/backing_track.py`,
`app/bootstrap.py`, `kroma-player.spec`

> **Superseded.** Vocal removal moved out of Kroma into a plugin, so the code
> named below is gone. See [`backingVM`](../../VIEWMODELS.md#backingvm--generating-instrumentals) for what
> Kroma still does.

---

## Context

Generating an instrumental means running a source-separation model, which means
PyTorch. Three facts make bundling it impossible:

- **PyTorch publishes no wheels for the Python this app runs on**, and even where
  it does, the version window is narrow and moves.
- **The right build depends on the user's accelerator.** A CUDA wheel, a ROCm
  wheel and a CPU wheel are three different downloads of very different sizes,
  and pinning one would be wrong for most people.
- **PyTorch is enormous.** A CUDA build would multiply a 215 MB release several
  times over, for a feature most users will never touch.

There is also no single way to *run* such a model. The pip package
(`audio-separator`) is the easy path, but someone with a ROCm or vendor-index
PyTorch build cannot safely install it: letting pip resolve its dependency tree
against that index is how a working GPU build turns into a CPU-only one.

---

## Decision

**Separation is delegated to an interpreter the user owns and configures**, the
same arrangement Kroma already has with ffmpeg and deno: not a Python package,
resolved at call time, and absent simply means this one feature is unavailable
rather than the app being broken.

- `app/separation/sidecar/separate.py` is executed **as a file path** by that
  interpreter. It imports nothing from `app` and nothing Kroma ships.
- Communication is a **line-oriented protocol on stdout** — `KROMA_DEVICES`,
  `KROMA_BACKEND`, `KROMA_STAGE`, `KROMA_PROGRESS`, `KROMA_OUTPUT`,
  `KROMA_ERROR`.
- **Two backends** are supported: `audio-separator`, and a source checkout of
  ZFTurbo's *Music-Source-Separation-Training* (MSST) pointed at by path.
- Models are the user's own, in `<vault>/.data/models/`. Kroma neither downloads
  nor validates them.

---

## Consequences

**The feature is genuinely optional.** `BackingTrackViewModel` is constructed
unconditionally and is inert with nothing configured, so the registry has no
conditional branches and the GUI has no missing context property to guard
against.

**Everything the caller parses is a `KROMA_*` line.** Anything else the child
prints — and all of stderr, where the model libraries log — is captured and
logged, never parsed. That is what stops a third party's logging format becoming
a dependency.

**Progress had to be scraped.** The sidecar installs a hook over the model's
chunk loop and maps it onto 20–92, leaving the ends for load and encode, so the
bar moves during the parts that are not the model.

**Two backends means the protocol is the seam.** Adding a third is a branch in
`choose_backend()` and a `run_*` function in the sidecar — **nothing on Kroma's
side changes.**

**Cancellation is process termination.** There is no finer boundary inside a
model inference, and the job is minutes long, so `SeparationRunner` keeps the
process handle. That is bookkeeping the export worker deliberately does *not*
carry, because its jobs are seconds long.

**Shutdown became mandatory.** `persist_app_state()` calls
`BackingTrackViewModel.shutdown()` **before anything else**, because a separation
still running after the window closed would hold the GPU with nowhere to deliver
its output.

**The frozen build has to ship the script as a data file.** A frozen build has no
source tree to point the child interpreter at, so `kroma-player.spec` carries
`separate.py` explicitly, and `sidecar/__init__.py` exists so tooling that walks
packages brings the directory along.

**Length has to be guaranteed, not measured.** A model returns however many
samples its windowing produced. `to_opus_exact()` pads with silence and cuts to
the mix's exact duration, so the instrumental is the right length **by
construction** — which is what `BackingTrackService.duration_matches()` requires
for the mid-playback toggle to be seamless.

---

## Alternatives considered

**Bundle PyTorch.** Wrong build for most users, and several hundred megabytes for
a feature most will not use.

**Make it an optional pip extra.** Would work for the CPU case and break exactly
the users who most want the feature — the ones with a vendor-index GPU build,
whose environment pip would quietly downgrade.

**Run the model in-process under Kroma's interpreter.** Requires PyTorch to have
a wheel for it, which is the constraint this decision exists because of.

**A web service.** Contradicts the whole shape of the application: this is an
offline library manager, and separation is the one thing a user might most want
kept local.

**Support only `audio-separator`.** Simpler, and excludes the users who already
have a working MSST checkout — which is what they used to get the model running
in the first place. Asking them to risk their environment to use Kroma would be
the wrong trade.

---

## See also

- [Degradation](../cross-cutting/degradation.md) — what absence means
