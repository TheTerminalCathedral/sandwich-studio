# Third-party components and licensing status

## Product code (this repository)

Licence: Apache License 2.0 (`LICENSE`, `NOTICE`, `LICENSE_POLICY.md`). This beta is published as a public pre-release.
The Human Sandwich method summary, adapted figure and short quotations in `HUMAN-SANDWICH.md`
are attributed to AI Madpakken and remain under CC BY 4.0; see `ATTRIBUTION.md`.

Origin: `sandwich_lettering/inherited/*` (3 files), `expressive.py`, `wrap_search.py`, `compact_layout.py`, `bounded_reflow.py`,
`compact_envelope.py`, `compact_balloon.py`, `bubble_features.py`, `union.cjs`, `raster.cjs`, `engine.py`, `server.py` and
`web/app.js`, `web/manual_editor.js`, `web/compact_ui.js`, `web/index.html` (all under `sandwich_lettering/`) are extracted or adapted from the owner's
private, unpublished lettering editor. `sandwich_studio/approvals.py`, `sandwich_studio/server.py`,
`sandwich_studio/web/studio.html`, `sandwich_lettering/panel_borders.py` and `qualify_faces.py` are new code that
re-implements behaviour of that private editor. The creator also made that editor (with AI assistance) and offers
this code under the same licence (Apache-2.0); no third-party copyright or licence notices were found in it. A per-file
origin record is kept by the owner outside this tree.

## Bundled in `examples/synthetic-project/` and `examples/synthetic-connected-project/`

| Component | Version | Licence | Source |
|---|---|---|---|
| Comic Neue Regular (both examples); Bold, Italic, Bold Italic (connected example only) (`ComicNeue-*.ttf`, Version 2.003) | name ID 5 as recorded in each `PROVENANCE.json` | SIL Open Font License 1.1 (`fonts/comic-neue/OFL.txt`) | google/fonts @ 869789e84da92782c144d83d69b64cec54905b5f, `ofl/comicneue/` |
| Demo artwork `art/PAGE_001_ART.png` | generated | Original, drawn by `tools/make_synthetic_project.py` from geometric primitives | this repository |
| Demo dialogue | — | Original | this repository |
| Connected demo artwork and dialogue | generated | Original, by `tools/make_synthetic_connected_project.py` (reuses the base generator's drawing) | this repository |
| Face qualification receipt `pages/PAGE_001/BOLD_FACE_QUALIFICATION.json` (connected example) | generated | Output of `python -m sandwich_lettering.qualify_faces`; regenerate after any code or font change | this repository |

Our reading of the OFL, which has not been legally reviewed: it appears to permit bundling and
redistribution with software if the licence accompanies the font and the font is not sold by itself.
The reserved font name rule concerns modified versions; the font here is unmodified.

## Created in a user's project by `sandwich_studio init`

| Component | Licence | Notes |
|---|---|---|
| Comic Neue Regular, Bold, Italic, Bold Italic (copied into `<project>/assets/fonts/comic-neue/` together with `OFL.txt` and `PROVENANCE.json`) | SIL Open Font License 1.1 | The same unmodified files listed above; the OFL text travels with them. |
| Demo story, page plan, character descriptions, master reference images and page artwork of *The Kettle Lighthouse* (`init --demo`) | Original | Written and drawn deterministically by `sandwich_studio/project_init.py`. No external or private material is used. |

Project creation and panel borders add no runtime dependency (panel borders use Pillow, already pinned). `sandwich_studio` uses the Python standard library and the
pinned packages already listed below (Pillow and fontTools at init time; the lettering core at run
time). The open items in the native canvas section below are carried forward unchanged.

## Installed at setup time (not bundled)

| Package | Pinned | Licence (as declared by the package) |
|---|---|---|
| uharfbuzz (Python) | 0.52.0 | Apache-2.0; bundles HarfBuzz (MIT, "Old MIT") |
| fonttools (Python) | 4.60.1 | MIT |
| pillow (Python) | 11.3.0 | MIT-CMU (HPND) |
| sharp (npm) | 0.35.5 (upgraded from 0.34.4) | Apache-2.0 |
| @img/sharp-win32-x64 (npm, installed on Windows x64) | 0.35.5 | Apache-2.0 AND LGPL-3.0-or-later (contains the prebuilt libvips binaries; on other platforms these come from `@img/sharp-libvips-*`) |
| @img/colour, detect-libc, semver (npm, transitive) | 1.1.0, 2.1.2, 7.8.6 | MIT, Apache-2.0, ISC |
| @napi-rs/canvas (npm; vector path union for connected balloons) | 0.1.100 | MIT (declared) |
| @napi-rs/canvas-win32-x64-msvc (npm, installed on Windows x64) | 0.1.100 | MIT (declared). The native binary statically contains Skia and further third-party code; see the section below. |

Licences above are the packages' own declared metadata, read from the installed copies on
2026-11-20; they have not been legally reviewed. npm transitive packages and their integrity
hashes are recorded in `package-lock.json`. Redistributing an installed copy that contains the
libvips binaries may carry LGPL-3.0 obligations (owner/legal review); this distribution does not
redistribute installations. Optional platform-specific packages in the lock (for example `@emnapi/runtime`, MIT, and
`tslib`, 0BSD, for wasm targets) are installed only on those platforms.

## Obligations by distribution form

Current distribution form: **source tree; the installer downloads the pinned packages from PyPI and the npm
registry.** The tree contains no third-party binaries other than the Comic Neue fonts. Classes used below:
**MANDATORY** (for this tree as distributed now), **APPLICABLE IF BUNDLED** (only if installed packages or binaries
are redistributed, for example in a bundled installer), **RECOMMENDED**, **NOT REQUIRED FOR CURRENT DISTRIBUTION**,
**UNRESOLVED** (needs an owner or legal decision). This is not a legal review.

| Item | Class | What it means |
|---|---|---|
| `LICENSE` (Apache-2.0) and `NOTICE` with every copy of Sandwich Studio; for modified copies also change notices and the retained notices | MANDATORY | Apache-2.0 section 4(a)–(d) |
| AI Madpakken attribution for the adapted and quoted parts (`HUMAN-SANDWICH.md` → *Attribution*) | MANDATORY | CC BY 4.0 section 3(a) |
| `OFL.txt` and the Comic Neue copyright line with every copy of the fonts; no sale of the fonts by themselves | MANDATORY | SIL OFL 1.1 |
| `LICENSES/` reproduced verbatim (canvas stack) | RECOMMENDED | the canvas binary is not in the tree; the texts document what `npm ci` installs |
| Per-file Apache headers in source files | RECOMMENDED (optional) | not required by Apache-2.0 |
| Notices of the packages installed at setup | NOT REQUIRED FOR CURRENT DISTRIBUTION | users obtain them from the registries under their own licences |
| sharp 0.35.5: Apache-2.0 text; licence texts of the libraries inside `@img/sharp-win32-x64` 0.35.5 (29 entries in the package's licence table: libvips 8.18.7 and 28 further libraries — 27 of them in `versions.json`, libnsgif only in the table; cairo under MPL 1.1; 8 LGPLv3 libraries including libvips); the LGPL-3.0 text **and the GPL-3.0 text it builds on**; the means for users to replace the LGPL library (corresponding source and build scripts of the sharp-libvips build); MPL source availability; the AOM patent licence and the libwebp `PATENTS` grant; FreeType's credit clause; the Independent JPEG Group statement; licences of the toolchain code statically linked into `libvips-42.dll` (LLVM `libc++abi`/`libunwind`, the mingw-w64 runtime, Rust crates of librsvg) | APPLICABLE IF BUNDLED | the texts have not been collected |
| Pillow 11.3.0 wheel: its `LICENSE`, plus aom (with `PATENTS`), dav1d (BSD-2-Clause) and the libwebp `PATENTS` grant, which that `LICENSE` does not cover | APPLICABLE IF BUNDLED | statically linked FreeType 2.13.3, Little CMS 2.17, libwebp 1.5.0, libavif 1.3.0, dav1d 1.5.1, aom 3.12.1, OpenJPEG 2.5.3, libtiff 4.7.0, libjpeg-turbo, zlib-ng |
| uharfbuzz 0.52.0 wheel: its Apache-2.0 text plus HarfBuzz's `COPYING` (HarfBuzz 12.1.0 is compiled in) | APPLICABLE IF BUNDLED | the wheel ships only the Apache-2.0 text |
| fonttools 4.60.1 wheel: `LICENSE` (MIT) and `LICENSE.external` (cu2qu Apache-2.0, Adobe AGL BSD-3-Clause, pyfilesystem2 MIT) | APPLICABLE IF BUNDLED | |
| @napi-rs/canvas 0.1.100 binary: the texts in `LICENSES/native-canvas/` | APPLICABLE IF BUNDLED | reproduced already |
| pip and its vendored packages (including certifi, MPL-2.0) and the CPython launchers in `.venv` (PSF-2.0) | APPLICABLE IF BUNDLED | only if a `.venv` folder is redistributed |
| Canvas binary open items 1–5 below (MPL-2.0 crates, patent licences, FreeType and "A OR B" choices, Microsoft runtime terms, possible LLVM compiler-rt objects) | UNRESOLVED | only matters if the binary is bundled |
| sharp/libvips open item 6 below: how LGPL replaceability is met for the monolithic `libvips-42.dll`; cairo's MPL 1.1 (upstream cairo is dual-licensed LGPL-2.1 / MPL 1.1; which option applies is not decided); possible MPL-2.0 crates in librsvg; the AOM patent licence | UNRESOLVED | only matters if the binaries are bundled |
| Open item 7: no legal review of the reproduced texts | UNRESOLVED | applies to any bundled distribution |

Installing from the registries does not remove every obligation: anyone who redistributes an installed copy (for
example a zipped folder with `.venv/` or `node_modules/`) is redistributing these binaries. Security updates of the
pinned packages remain the maintainer's task; versions are not changed silently.

## Native canvas binary (`@napi-rs/canvas` 0.1.100, `skia.win32-x64-msvc.node`, `icudtl.dat`)

The upstream package ships no notices for the code compiled into its native binary. The components
below were identified from upstream sources, and their licence files are reproduced **verbatim**,
unmodified, under `LICENSES/native-canvas/` (fetched at the exact revisions shown).
The inclusion status of each component is evidenced against the actual build output and the shipped
binary; see `third_party/INVENTORY.json` (fields `inclusion_status`, `evidence`).

- upstream: github.com/Brooooooklyn/canvas tag `v0.1.100` (commit `db337893b9b53483050ca7b24c6d306e4da06741`)
- Skia submodule `fe2718df5f53a681087be6f0539045ca1b4b8c09` (`SK_MILESTONE` 148)
- build configuration: `scripts/build-skia.js` at that tag; each `skia_use_system_*` is `false`, so the libraries are compiled in
- library revisions: Skia `DEPS` at that commit

| Component | Revision (Skia DEPS) | Licence (as stated in the reproduced file) | File in `LICENSES/native-canvas/` |
|---|---|---|---|
| @napi-rs/canvas | 0.1.100 | MIT | `napi-rs-canvas/LICENSE` |
| Skia (incl. SVG, PDF, Skottie, SkParagraph, SkShaper modules) | fe2718df… (m148) | BSD-3-Clause | `skia/LICENSE` |
| ICU (code + `icudtl.dat`, data `icudt74l`, ICU 74.2) | 364118a1… | Unicode License V3 (+ third-party data terms in the same file) | `icu/LICENSE` |
| FreeType | 264b5fbf… | Dual: FreeType License (FTL) or GPLv2; which option is relied on is an open owner/legal decision (texts for both options are reproduced) | `freetype/LICENSE.TXT`, `freetype/FTL.TXT`, `freetype/GPLv2.TXT` |
| HarfBuzz | 9cb1fee5… | "Old MIT" | `harfbuzz/COPYING` |
| Expat | 6154446f… | MIT | `expat/COPYING` |
| libjpeg-turbo (3.1.0) | e14cbfaa… | IJG + BSD-3-Clause + zlib | `libjpeg-turbo/LICENSE.md`, `libjpeg-turbo/README.ijg` |
| libpng | d5515b5b… | PNG Reference Library License v2 | `libpng/LICENSE` |
| libwebp | 845d5476… | BSD-3-Clause + patent grant | `libwebp/COPYING`, `libwebp/PATENTS` |
| Wuffs | e3f919cc… | Apache-2.0 | `wuffs/LICENSE` |
| zlib (Chromium, 1.3.0.1) | 646b7f56… | zlib; plus a BSD-style licence for the Chromium-authored SIMD/optimisation files compiled in, whose headers point to the Chromium source repository LICENSE (reproduced from chromium/src @ 0b7aaa4b, not pinned by Skia) | `zlib/LICENSE`, `zlib/CHROMIUM_LICENSE` |
| libjxl (JPEG XL decode; `skia_use_libjxl_decode` is true on x64) | a205468b… | BSD-3-Clause + patent grant | `libjxl/LICENSE`, `libjxl/PATENTS` |
| Highway (used by libjxl) | 42436025… | Apache-2.0 (the only licence file at this revision) | `highway/LICENSE` |
| Brotli (`skia_use_freetype_woff2`, libjxl) | 6d03dfbe… | MIT | `brotli/LICENSE` |

Inclusion evidence for this table: the ten Skia static libraries of release
`skia-fe2718df` for `x86_64-pc-windows-msvc` (sha256 equal to the GitHub asset digests, uploaded
before the build) list the compiled `third_party/externals/*` objects; the shipped binary's own
strings confirm all rows except libwebp and Highway, which are confirmed in the build only.

## Identity and provenance of the Windows x64 binary

- `@napi-rs/canvas-win32-x64-msvc@0.1.100`, integrity
  `sha512-MyT1j3mHC2+Lu4pBi9mKyMJhtP6U7k7EldY7sj/uS5gJA65gTXt8MefJQXLJo5d/vZbuWmfxzkEUNc/urV3pHA==`
  (identical to `package-lock.json`); files `skia.win32-x64-msvc.node`
  (sha256 `0f76fb0648fbff832856f6ce202059fc3fa38be7ad925300e96935906ea11132`) and `icudtl.dat`
  (sha256 `9ae98c06cbb0ea43c5cd6b5725310c008c65e46072421a1118cb88e1de9a8b92`).
- The binary is the npm-published prebuilt, not a local rebuild. Its npm SLSA v1 provenance names
  github.com/Brooooooklyn/canvas commit `db337893b9b53483050ca7b24c6d306e4da06741`, workflow
  `.github/workflows/CI.yaml`, run 24946011177 (attempt 2). The PE timestamp (2026-04-26T02:17:35Z)
  falls inside that run's x86_64-pc-windows-msvc job. Built with Rust 1.94.1, MSVC toolset 14.44,
  static C runtime.
- Upstream does not publish a `Cargo.lock` (it is git-ignored and CI resolves fresh). The crate set
  below comes from a **reconstruction**: `third_party/canvas-0.1.100.RECONSTRUCTED.Cargo.lock`, made by
  cargo 1.94.1 with every crate held to the newest version published before the Windows job started
  (2026-04-26T02:11:56Z). All 17 crate versions visible as source paths inside the binary match it.
  The reconstruction is evidence, not the upstream lockfile; rows not seen in the binary are marked
  `LIKELY_BUT_UNVERIFIED` in the inventory.

## Rust crates linked into the Windows x64 binary (63, reconstructed)

Licence files are reproduced verbatim from each checksum-verified `.crate` under
`LICENSES/rust-crates/<name>-<version>/`; six crates publish no licence file, and their text is taken
from the crate's own repository at the VCS commit recorded in the `.crate`. Where a crate offers a
choice ("A OR B"), all texts it ships are reproduced and **no option has been selected**. Build-time
crates and proc-macros (22) and crates of the reconstructed lock that only apply to other platforms (10)
are listed in the inventory as `NOT_INCLUDED`. `siphasher` has no licence text in its crate or repository,
only a `COPYING` pointer to Apache-2.0 or MIT. That file is reproduced, together with the Apache-2.0
text from apache.org; no holder-provided MIT text exists for it.

| Crate | Version | Licence (declared) | Inclusion |
|---|---|---|---|
| aho-corasick | 1.1.4 | Unlicense OR MIT | CONFIRMED_IN_DISTRIBUTION |
| anyhow | 1.0.102 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| base64-simd | 0.8.0 | MIT | CONFIRMED_IN_DISTRIBUTION |
| bitflags | 2.11.1 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| bytemuck | 1.25.0 | Zlib OR Apache-2.0 OR MIT | LIKELY_BUT_UNVERIFIED |
| byteorder | 1.5.0 | Unlicense OR MIT | LIKELY_BUT_UNVERIFIED |
| cfb | 0.7.3 | MIT | CONFIRMED_IN_DISTRIBUTION |
| color_quant | 1.1.0 | MIT | CONFIRMED_IN_DISTRIBUTION |
| cssparser | 0.37.0 | MPL-2.0 | CONFIRMED_IN_DISTRIBUTION |
| cssparser-color | 0.5.0 | MPL-2.0 | LIKELY_BUT_UNVERIFIED |
| ctor | 0.10.1 | Apache-2.0 OR MIT | LIKELY_BUT_UNVERIFIED |
| dtoa | 1.0.11 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| dtoa-short | 0.3.5 | MPL-2.0 | LIKELY_BUT_UNVERIFIED |
| dtor | 0.8.1 | Apache-2.0 OR MIT | LIKELY_BUT_UNVERIFIED |
| fnv | 1.0.7 | Apache-2.0 / MIT | LIKELY_BUT_UNVERIFIED |
| futures | 0.3.32 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| futures-channel | 0.3.32 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| futures-core | 0.3.32 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| futures-executor | 0.3.32 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| futures-io | 0.3.32 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| futures-sink | 0.3.32 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| futures-task | 0.3.32 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| futures-util | 0.3.32 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| gif | 0.14.2 | MIT OR Apache-2.0 | CONFIRMED_IN_DISTRIBUTION |
| imagesize | 0.14.0 | MIT | LIKELY_BUT_UNVERIFIED |
| infer | 0.19.0 | MIT | LIKELY_BUT_UNVERIFIED |
| itoa | 1.0.18 | MIT OR Apache-2.0 | CONFIRMED_IN_DISTRIBUTION |
| libaom-sys | 0.17.2+libaom.3.11.0 | BSD-2-Clause | LIKELY_BUT_UNVERIFIED |
| libavif | 0.14.0 | BSD-2-Clause | LIKELY_BUT_UNVERIFIED |
| libavif-sys | 0.17.0+libavif.1.0.4 | BSD-2-Clause | LIKELY_BUT_UNVERIFIED |
| libc | 0.2.186 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| libloading | 0.9.0 | ISC | LIKELY_BUT_UNVERIFIED |
| libmimalloc-sys2 | 0.1.54 | MIT | LIKELY_BUT_UNVERIFIED |
| memchr | 2.8.0 | Unlicense OR MIT | CONFIRMED_IN_DISTRIBUTION |
| mimalloc-safe | 0.1.58 | MIT | LIKELY_BUT_UNVERIFIED |
| napi | 3.8.5 | MIT | CONFIRMED_IN_DISTRIBUTION |
| napi-sys | 3.2.1 | MIT | CONFIRMED_IN_DISTRIBUTION |
| nohash-hasher | 0.2.0 | Apache-2.0 OR MIT | LIKELY_BUT_UNVERIFIED |
| nom | 8.0.0 | MIT | CONFIRMED_IN_DISTRIBUTION |
| num_cpus | 1.17.0 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| outref | 0.5.2 | MIT | LIKELY_BUT_UNVERIFIED |
| phf | 0.13.1 | MIT | LIKELY_BUT_UNVERIFIED |
| phf_shared | 0.13.1 | MIT | LIKELY_BUT_UNVERIFIED |
| pin-project-lite | 0.2.17 | Apache-2.0 OR MIT | LIKELY_BUT_UNVERIFIED |
| regex | 1.12.3 | MIT OR Apache-2.0 | CONFIRMED_IN_DISTRIBUTION |
| regex-automata | 0.4.14 | MIT OR Apache-2.0 | CONFIRMED_IN_DISTRIBUTION |
| regex-syntax | 0.8.10 | MIT OR Apache-2.0 | CONFIRMED_IN_DISTRIBUTION |
| rgb | 0.8.53 | MIT | LIKELY_BUT_UNVERIFIED |
| rustc-hash | 2.1.2 | Apache-2.0 OR MIT | LIKELY_BUT_UNVERIFIED |
| serde | 1.0.228 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| serde_core | 1.0.228 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| serde_json | 1.0.149 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| siphasher | 1.0.2 | MIT/Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| slab | 0.4.12 | MIT | LIKELY_BUT_UNVERIFIED |
| smallvec | 1.15.1 | MIT OR Apache-2.0 | CONFIRMED_IN_DISTRIBUTION |
| thiserror | 2.0.18 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| tokio | 1.52.1 | MIT | CONFIRMED_IN_DISTRIBUTION |
| tokio-stream | 0.1.18 | MIT | LIKELY_BUT_UNVERIFIED |
| uuid | 1.23.1 | Apache-2.0 OR MIT | LIKELY_BUT_UNVERIFIED |
| vsimd | 0.8.0 | MIT | LIKELY_BUT_UNVERIFIED |
| weezl | 0.1.12 | MIT OR Apache-2.0 | CONFIRMED_IN_DISTRIBUTION |
| windows-link | 0.2.1 | MIT OR Apache-2.0 | LIKELY_BUT_UNVERIFIED |
| zmij | 1.0.21 | MIT | LIKELY_BUT_UNVERIFIED |

## Further native code inside the Windows x64 binary

| Component | Version | Licence (as stated in the reproduced file) | File(s) | Inclusion |
|---|---|---|---|---|
| libaom (via `libaom-sys`, AV1 encoder + decoder for AVIF) | 3.11.0 | BSD-2-Clause + Alliance for Open Media Patent License 1.0 | `native-avif/libaom/LICENSE`, `native-avif/libaom/PATENTS` | CONFIRMED_IN_DISTRIBUTION |
| libaom `third_party/` fastfeat, vector, x86inc, SVT-AV1 (convolve headers) | as vendored | see files (SVT-AV1 has its own patent licence) | `native-avif/libaom-third_party/*` | LIKELY_BUT_UNVERIFIED (build configuration) |
| libaom `third_party/` libyuv, libwebm | — | — | — | NOT_INCLUDED (example/tool targets only) |
| libavif (via `libavif-sys`) | 1.0.4 | BSD-2-Clause (file also lists third-party notices) | `native-avif/libavif/LICENSE` | CONFIRMED_IN_DISTRIBUTION |
| mimalloc (via `libmimalloc-sys2`, v2 tree) | 2.3.1 | MIT | `mimalloc/LICENSE` | CONFIRMED_IN_DISTRIBUTION |
| Rust standard library | 1.94.1 | MIT OR Apache-2.0, exceptions in COPYRIGHT | `rust-std/*` | CONFIRMED_IN_DISTRIBUTION |
| std's crates.io and path dependencies (cfg-if 1.0.4, foldhash 0.2.0, hashbrown 0.16.1, rustc-demangle 0.1.26, compiler_builtins 0.1.160, …) | per inventory | per inventory | `rust-crates/*`, `rust-std/*` | LIKELY_BUT_UNVERIFIED |
| Microsoft C/C++ runtime (vcruntime) and STL, statically linked (`+crt-static`) | linker 14.44; object builds 33145/35207/35225 | Microsoft distributable-code terms (**not reproduced**) | — | CONFIRMED_IN_DISTRIBUTION |
| Universal C Runtime (UCRT), statically linked | Windows SDK (version not determined) | Windows SDK terms (**not reproduced**) | — | CONFIRMED_IN_DISTRIBUTION |
| Possible LLVM compiler-rt objects from clang-cl (Skia build) | — | Apache-2.0 WITH LLVM-exception, if present | — | UNKNOWN |

`LICENSES/SHA256SUMS.txt` lists every reproduced file with its sha256.

## Open items requiring owner / legal review (not resolved here)

1. **MPL-2.0** (`cssparser`, `cssparser-color`, `dtoa-short`): file-level copyleft. Distributing the
   binary may carry source-availability and notice terms for the covered files (owner/legal review).
2. **Patent licences**: AOMedia Patent License 1.0 (libaom, and SVT-AV1's own patent file); patent
   grants with libwebp and libjxl. All are reproduced verbatim, but they have not been reviewed.
3. **Licensee choices**: FreeType (FTL or GPLv2) — in the canvas binary, and also inside the sharp/libvips and Pillow
   binaries — and every "A OR B" crate. No option is selected here.
4. **Microsoft runtime terms**: the static MSVC runtime, STL and UCRT are inside the binary, but the
   applicable Microsoft / Windows SDK terms were not retrieved.
5. **How it is distributed**: today the binary reaches users through `npm ci` from the npm registry
   and is not bundled in this tree. Whether these obligations fall on this project depends on how a
   release ships the package (for example in a bundled installer). That is an owner/legal question.
6. **sharp / @img/sharp-win32-x64 0.35.5** (audited at the locked and installed package, after the binary audit; the
   detailed list is in *Obligations by distribution form* above):
   sharp is Apache-2.0; the Windows binary package declares Apache-2.0 AND LGPL-3.0-or-later and contains libvips
   8.18.7 and 27 further libraries listed in `versions.json` (the package's licence table adds libnsgif; upgraded from
   0.34.4 / libvips 8.17.2; for example `spng` left and `uhdr` arrived).
   Per its own README table they are under BSD, MIT, zlib, FreeType, libpng and libtiff licences, MPL 1.1 (cairo),
   LGPLv3 (libvips, glib, pango, librsvg, libheif, libexif, fribidi, proxy-libintl) and the AOM patent licence (aom).
   Their verbatim texts have not been collected; this matters only if the binaries are bundled. The native code
   inside the Python wheels (Pillow, uharfbuzz) is likewise documented at package level only.
7. **No legal review** of any text reproduced here.
