"""Whose place a balloon's tail points at (0.9.1). Reads only; never guesses.

A SPEAKER_TARGET region carries no name. What is known with certainty is: the balloons the page was made with
(INITIAL_STATE.json) each point at their own speaker's place, and a place the HUMAN chose for a line belongs to that
line's speaker. A balloon that an earlier version pointed somewhere by itself is no evidence. When a speaker has no such
place in a panel, or more than one, the place is not known, and the HUMAN is asked."""

CHOSEN = 'HUMAN_CHOICE'


def key(name): return ' '.join(str(name or '').split()).casefold()


def places(state, panel):
    """{id: region} of the speaker places in a panel."""
    return {r['id']: r for r in state.get('regions', []) if r.get('panel') == panel and r.get('kind') == 'SPEAKER_TARGET'}


def owners(state, initial, panel):
    """{region id: {speaker key: name}} as far as it is certain."""
    here = places(state, panel); out = {}
    known = [b for b in (initial or {}).get('balloons', [])] + [b for b in state['balloons'] if (b.get('provenance') or {}).get('tail_target') == CHOSEN]
    for b in known:
        if b.get('panel') == panel and key(b.get('speaker')) and b.get('target_id') in here: out.setdefault(b['target_id'], {})[key(b['speaker'])] = b['speaker']
    return out


def known_place(state, initial, panel, speaker):
    """The one place that is certainly this speaker's in this panel, or None."""
    mine = [r for r, who in owners(state, initial, panel).items() if key(speaker) in who]
    return mine[0] if key(speaker) and len(mine) == 1 else None


def place_name(state, initial, panel, rid):
    who = owners(state, initial, panel).get(rid)
    return f"the place of {' and '.join(sorted(who.values()))} ({rid})" if who else f'a place whose speaker is not known ({rid})'


def ready_for_a_tail(state, initial, b):
    """A balloon that is to get a tail needs a place to point at. A caption's own place is used when it still has one, else
    the certain place of its speaker. Otherwise a clear refusal that names the balloon."""
    if b.get('target_id') in places(state, b['panel']): return
    who = (b.get('speaker') or '').strip()
    if not who: raise ValueError(f"CAPTION_HAS_NO_SPEAKER: {b['id']} is a caption without a speaker, so its tail would point at nobody. It stays a caption. To make it speech, give it a speaker with Edit dialogue in Pages.")
    rid = known_place(state, initial, b['panel'], who)
    if rid is None: raise ValueError(f"SPEAKER_PLACE_NOT_KNOWN: it is not known where {who} is in panel {b['panel'][1:]}, so {b['id']} gets no tail. Choose the place with Edit dialogue in Pages.")
    b['target_id'] = rid


def can_have_a_tail(state, initial, b):
    return b.get('target_id') in places(state, b['panel']) or known_place(state, initial, b['panel'], b.get('speaker')) is not None
