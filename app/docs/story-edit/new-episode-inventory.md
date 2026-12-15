# New-episode inventory (independent discovery/production test)

Date: 2026-12-15. Evidence kinds: **VERIFIED** = read from the owner database, the disk or a doc in this repo.

## Request

Casey wants the next discovery/production test on a genuinely different, explicitly authorised long-form episode. Not the Serhant episode (kept as a same-episode regression) and not the Higgsfield 20VC source (excluded).

## What was checked (VERIFIED)

| Place | Finding |
|---|---|
| Owner database (`app/data/clipops.sqlite3`, port 8765) | One campaign (`cmp_serhant`), one source (`src_serhant`). No other campaign or source record. |
| `campaigns/` on disk | `serhant-insidedeal` and `higgsfield-20vc` only. Higgsfield is excluded. |
| `docs/15` campaign survey | Lists other open campaigns (for example Gurudev, Laboratory, MoorHouse). None was joined, none has an official source-footage link on record, and none has an owner authorisation note. |
| Disk scan of Videos, Downloads, Desktop, Documents and `C:\dev` for videos over 200 MB | Only the two campaign sources above (plus a second copy of the Serhant file in Downloads) and the Day-1 spike fixtures in `C:\dev\spike-media` (a NASA podcast, a press-conference recording, public speeches). The fixtures were fetched for the Clipsmith technical spike (docs/09). They have no campaign, no brief and no owner authorisation note, so they are **not** an authorised campaign episode and were not used. |

**Conclusion: there is no third authorised episode.** No campaign was joined, no media was acquired, nobody was contacted.

## Exactly what is needed to run the independent test

1. An official campaign brief (text or a link the owner can open) for a campaign that is neither Serhant nor Higgsfield, with its rules on: real footage only or not, AI/generated footage, graphics, music, SFX, disclosure, duration.
2. The official source-footage link or file the campaign supplies for a long-form episode (the campaign's own "source" page, not a re-upload).
3. A one-line owner authorisation note: "I joined this campaign and am authorised to use this source."
4. Optionally the campaign's own B-roll or asset pack, if it supplies one (this is what would let the contextual B-roll path pick real footage).

With those, the owner adds the campaign and source in the app (Campaigns, then Add source). Production, discovery, the near-miss path and B-roll all run on it unchanged.

## What this means for B-roll proof

- **Live fix / regression:** the Serhant episode can only show honest skips and fallbacks. Its brief says real campaign footage only, the episode contains no illustrative footage that is separate from the speakers, and no cleared library footage exists.
- **Genuinely independent proof of the footage path** needs the new episode (or a campaign asset pack). Until then the footage-selection path is proven only with synthetic fixtures in tests, which is a regression test and not independent proof.
