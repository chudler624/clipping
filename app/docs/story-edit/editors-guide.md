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
| Wide view (the same moment of the same shot, shown whole) | A line is made clearer by seeing the whole frame the speaker is in, or a figure chip would otherwise have to sit on a face. It is the only picture-level alternative that is always honest: no other footage is borrowed | The first 2 s or last 2 s of the clip; across a splice (the renderer refuses it) |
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

## Known limits (as of catalog 1.4.0)

- **Figure chips are now placed by measurement, not by a fixed zone.** The software finds the face in sampled frames of the clean clip and puts the chip in the largest clear band (or a compact chip beside the head when the head fills the frame, as in P03). After the render, the same sampled frames of the NEW version are compared with the clean version, and a chip that lands on a face is flagged ("covers the speaker's face"). Earlier versions of this guide said the chip sat in a fixed zone: that was wrong for P03, where it covered the mouth.
- **A shot of someone speaking is never put under another person's voice, and a reaction from elsewhere in the episode is never presented as a reaction to this line.** Source cutaways of that kind were withdrawn (status `renderer_supported`, proofs kept as history). The honest picture alternatives are the wide view and a graphic; a graphic alone is never called B-roll.
- A push-in rescales the picture area inside the headline band layout; the band above it is a blurred copy of the picture's top edge and can show a faint streak during a zoom.
- Fact cards and location cards are covered by tests with a real render of a synthetic clip, but have not yet been rendered and inspected on a real episode clip, so they keep the status `renderer_supported`, not `render_proven`.
- **No property or B-roll footage exists in the Serhant episode** (checked by scene detection over the whole 51 minutes and by looking at frames: it is one edited stream of Serhant close-ups, host close-ups and, twice, a wide two-shot). The only cutaway shots that exist are short host shots from other moments of the episode. They are real and authorised, but a host shot while the guest speaks is not a reaction to the guest's line. Each carries that restriction. A graphic is not a substitute for a real shot and is never counted as one.
- A cutaway sits under the headline, captions and watermark, which stay on screen.
- **The music bed is dialogue-first and is meant to be heard.** The level sits between -24 and -6 dB under the dialogue (default -8), ducks about 10 dB while someone speaks, and is band-limited (80 Hz to 5 kHz) so it cannot mask consonants. Measured on the revision-2 versions: 18 to 19 dB under the speech and 7 to 8 dB under it in pauses. These are measurements, not a listening test: whether the bed is loud enough or pleasant is a decision for your ears (an earlier note said "too quiet" for P03 v3; that is unverified and only a listen can settle it). Use "Music quieter / louder" in the Story tab.
- Sound accents: one (a light whoosh on the cutaway) is used on a real clip; other effect types are not yet proven.
- Re-rendering a clip today does not always reproduce the original file exactly (for P03, the audio is offset by about 20 ms and the picture differs slightly everywhere; P05 reproduces exactly). Compare Story Edit versions against each other and against the control re-render, not only against the original.
- The 18 seeded sound assets are original, synthesised, and have been measured but not listened to by the assistant; all are marked experimental and none is cleared for a campaign.

## How to ask for changes (Stage E: human controls)

Open a clip, then the **Story** tab. Choose a plan ("Choose a plan"), then either:

1. **Use the buttons on each edit**: Remove, 0.5 s earlier, 0.5 s later, Shorter, Longer, Subtler, Stronger (zooms); and on the audio: Music quieter, Music louder, Remove music, Replace music (by mood), Effects quieter, Leave the ending clean. Each press is added to a list of staged changes.
2. **Or type a request in your own words**, for example "Make the music quieter", "Remove the cutaway at 12 seconds", "Move that graphic two seconds earlier", "Use a more subtle punch-in", "Make this section less visually busy", "Trim .25 seconds from the end", "Generate a better headline". The software maps the request to checked operations and lists back anything it could not map or must refuse (and why).

Then press **Preview the change** (nothing is saved) or **Create revised plan** (saved as a NEW plan; the old plan is never edited). **A plan is not a render**: the Story tab says "Planned, not rendered" until you press one of the three render buttons, and that always makes a NEW version beside the clean one. The new version is checked on its own frames (the edits are looked for in the picture, and the music balance is measured) and scored on its own; nothing is inherited, and nothing is approved for you.

Requests that need the engine rather than the plan are routed, not faked: trimming the ending is a clean revision, "a better headline" opens headline options, "another treatment" asks for a new plan.

### Preferences (what the software may remember)

If you make the same kind of change on two DIFFERENT clips (say, "music quieter"), the app offers it as a **preference**. It does nothing until you confirm it and choose a scope: everywhere, one campaign, one content category (you set a clip's category yourself), or one editorial preset. A more specific scope wins over a wider one. Each Story plan records which preference set shaped it, and a preference can be turned off at any time. One-off requests are never turned into preferences. There is no learning beyond this explicit, owner-confirmed list.

### Choosing Story Edit when you start production

In a campaign's Production card you can choose **Clean Edit** (the default; what production always made) or **Story Edit**, and which treatments are allowed: pictures, and/or music and sound. In Story Edit, each clean clip is made first; a Story plan and a second version follow as a NEW version. If the planner chooses nothing, the clip stays as it is and says so.
