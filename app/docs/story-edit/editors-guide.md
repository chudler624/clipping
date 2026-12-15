# Editor's guide: when to edit a clip, and when to leave it alone

For the owner and for the planner's prompt. The machine-readable source of truth is [`app/story/technique_catalog.json`](../../story/technique_catalog.json) (versioned; every technique has a status that says what has actually been proven). This page is the short version of how to use it.

## The rule that comes first

**Doing nothing is a valid edit.** A talking-head podcast clip is usually best as one clean, well-captioned shot. Add something only when a specific line the speaker says is made clearer or stronger by it, and be able to point at that line. No fixed intervals ("something every 3 seconds"), no edit because a technique exists.

Every Story Edit in this app records: the technique, the exact words it is based on (quote), the time it covers, why, and how sure the planner was. If you cannot read the reason and agree, remove the edit.

## What each technique is for

| Technique | Use it when | Leave it out when |
|---|---|---|
| Emphasis push-in (about 3 s, small zoom) | The speaker lands the point of the clip or a stressed claim, and the face is the story | The line is quiet or hesitant, another edit is already on screen, or it would fall in the first 1.2 s |
| Gradual push-in (4 to 12 s, barely noticeable) | A longer passage builds toward something (a confession, a turn), where you want the viewer to lean in | The passage is short or the speaker is moving a lot |
| Figure chip (small box with the number) | The speaker says a number that a distracted viewer would otherwise miss ("20 million people watched it") | The number is vague ("a lot"), appears twice in the same breath, or has several figures: pick one or none |
| Fact card (cutaway to a plain card) | A striking fact is the whole point and the line is not emotional. The speaker is hidden, so use it rarely | The speaker's face carries the line; the first 2 s or last 2 s of the clip |
| Location card | A place name is the context a cold viewer needs | The place is obvious or incidental |
| Source-footage cutaway (a real shot from the same authorised episode, about 1 to 5 s) | A quoted line is made clearer by seeing a real moment from the same conversation, and the shot is honest about what it is. The speaker's voice carries on under it and the picture returns to them | There is no truthful shot to show. The first 2 s or last 2 s of the clip. Never present it as a reaction to the line or as footage of what is being discussed: the library records this restriction and the Story tab prints it |
| Quiet music bed (ducks under speech) | The subject is neutral or explanatory and the clip would otherwise feel bare | The speaker is emotional, intense or vulnerable; the bed's licence is not cleared for where it will be posted |
| Sound accent | Very rarely, with a graphic, at low level | Almost always |
| Dialogue only | The default. Often best | Never "wrong" |

Not yet buildable (listed in the catalog as `cataloged` or `experimental`, so the planner cannot choose them): photo cutaway (needs a licensed photograph), name title, cold-open hook, reframe toward another point of the frame.

## What the software guarantees, and what it does not

- **Figures are exactly what was said.** A chip showing "$25M" when the words say "20 million" is refused and listed under "Left out". The number on screen is checked against the quoted words, including "20M" = "20 million". Words in the label are not checked word-for-word; any number in a label is.
- **Placement uses the clip's own caption timing.** The planner names the words; software finds them in the captions and times the edit to them. Inside one caption line the timing is estimated by character position, and the plan says so. Expect edits to start within a fraction of a second of the words, not frame-exact.
- **Cutaways never cover the first or last 2 seconds; zooms never start in the first 1.2 s; edits are capped by length** (at least 2, and about one per 9 seconds). Overlapping edits are resolved by priority and the loser is listed.
- **A render is always a new version.** The clean version, its approval and its file are never changed. A Story Edit version is never approved by inheritance; it is assessed and decided on its own.
- **If the edit did not reach the picture, nothing is registered.** The render is refused when the renderer did not receive the plan, or when the finished file is byte-identical to the original. (A real render once finished "successfully" with no edit; both checks exist because of that.)
- **Audio is dialogue-first.** Music sits well under the speaker, ducks further while they talk, fades in and out, and the finished loudness must land within 0.25 LU of the dialogue-only version. The picture stream is copied, never re-encoded, by the audio step. Measured, not judged by ear: these are the numbers in the version's record, and they do not say the mix sounds good.
- **Rights are checked at render time, not plan time.** A revoked or blocked asset stops the render. Music marked "preview only" plays in Review but cannot reach Ready to Post until it is cleared for that campaign.

What it does **not** guarantee: that an edit improves a clip, that a viewer will stay longer, or that two versions will perform differently. Versions A, B and C are made for you to compare by eye and ear. Nothing here predicts views or retention.

## Known limits (as of catalog 1.2.0)

- The figure chip sits in the "chest zone" (about half way down the frame), chosen for one speaker framed head and shoulders. A different framing can put it somewhere awkward; check the frame, and move or remove it.
- A push-in rescales the picture area inside the headline band layout; the band above it is a blurred copy of the picture's top edge and can show a faint streak during a zoom.
- Fact cards and location cards are covered by tests with a real render of a synthetic clip, but have not yet been rendered and inspected on a real episode clip, so they keep the status `renderer_supported`, not `render_proven`.
- **No property or B-roll footage exists in the Serhant episode** (checked by scene detection over the whole 51 minutes and by looking at frames: it is one edited stream of Serhant close-ups, host close-ups and, twice, a wide two-shot). The only cutaway shots that exist are short host shots from other moments of the episode. They are real and authorised, but a host shot while the guest speaks is not a reaction to the guest's line. Each carries that restriction. A graphic is not a substitute for a real shot and is never counted as one.
- A cutaway sits under the headline, captions and watermark, which stay on screen.
- The music level can be set on a plan (`music_level_db`, between -24 and -9 dB under the dialogue; the default is -17). The demo versions use -13: about 12 dB under speech, clearly there, never competing. It was measured, not listened to by the assistant.
- Sound accents: one (a light whoosh on the cutaway) is used on a real clip; other effect types are not yet proven.
- Re-rendering a clip today does not always reproduce the original file exactly (for P03, the audio is offset by about 20 ms and the picture differs slightly everywhere; P05 reproduces exactly). Compare Story Edit versions against each other and against the control re-render, not only against the original.
- The 18 seeded sound assets are original, synthesised, and have been measured but not listened to by the assistant; all are marked experimental and none is cleared for a campaign.

## How to ask for changes

In Review, open the **Story** tab for the clean version: plan, read the edits, render pictures only, render pictures and audio, then compare. If the planner proposes nothing you want, `POST /api/versions/{id}/story-plans/manual` accepts a plan you write yourself (body `{answer, note}`); it goes through the same validation, rights and render checks. If you dislike an edit, say what to remove or change in Notes (human Story Edit controls arrive in Stage E); do not approve a version you have not watched with the sound on.
