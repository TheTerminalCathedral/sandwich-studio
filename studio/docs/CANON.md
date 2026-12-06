# CANON checks

The CANON documents (`DOCUMENTS.md`, type `CANON` with a category: `STORY`, `CHARACTERS`, `SYSTEMS`, `WORLD`, `VISUAL`)
say what is true of the book. These checks read them, the story, the pages and the master library (`MASTERS.md`).
Except setting a page's visible cast, they are read only and advice: nothing is decided, appointed or changed, and you
decide what to do with what they say.

## Candidates and superseded versions

`canon.status` (Studio: **Production → Check canon**) lists every CANON document by category with:
- its **CURRENT** version: appointed by the HUMAN, or only an imported label;
- its **candidates**: the versions added after the CURRENT one, not appointed;
- its **superseded** versions: those before the CURRENT one.

A document without a CURRENT version has only candidates. Versions are never changed or removed; appointing a
candidate is the HUMAN decision `DOCUMENT_APPOINT`, as for every document.

## The style authority

The **style authority** is the one CANON document of category `VISUAL` whose CURRENT version the HUMAN appointed.
- Every image work order (artwork from a direction, composition proposals, repairs, reworks, borders) gets it as a
  read-only input, bound by its version. Another appointed version makes the order stale.
- When none is appointed, or when two are, no style is given and none is chosen: `canon.status` says
  `STYLE_AUTHORITY_NOT_APPOINTED` or `STYLE_AUTHORITY_AMBIGUOUS`. When a document cannot be read (it might be a style), no style is chosen past it: `STYLE_AUTHORITY_UNVERIFIED`. This withholds a style and blocks no work.

## Who is on a page

`canon.sweep` (all pages, or `pages=…`) says, per page:
- **`SPEAKER_NOT_IN_LIBRARY`**: a speaker of the page's dialogue that is no entry of the library. Speakers are found by
  the story's speaker id, else by name.
- **`SPEAKER_NOT_IN_VISIBLE_CAST`**: a speaker who is not in the page's visible cast, alone or as a member of a group in
  it.
- **`CAST_NOT_READY`**: an entry of the visible cast that has no approved or selected identity (a character), a member
  that is not ready (a group), no reference file (a location or prop), or only rejected files.

Per scene of the appointed story, it reports the speakers the library does not have (`SCENE_SPEAKER_NOT_IN_LIBRARY`).

### The visible cast

`page.set_cast page=… masters=A,B,HARBOUR` sets who and what a page shows: library ids of every kind, or none. It is
a new revision of the project; the answer gives the cast before.

## Related sources

`master.link_source entity=… document=… version_id=… heading=…` links a library entry to a section of a document
version: the text under that heading, to the next heading of the same level, at most 16 KB. The Masters view shows it
with the entry. It is checked by hash, and it says when the version is no longer the document's CURRENT one.

## Limits

- **Who is visible:** the sweep knows the speakers and the visible cast. It does not look at the artwork to find who is
  drawn.
- **No retiring:** a whole document is not archived or retired; its versions stay as candidates or superseded.
- **Scene sweep:** it needs an appointed story.
