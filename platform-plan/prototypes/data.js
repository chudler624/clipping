/* Shared prototype data for the three design directions.
 * Every record carries `real: true` (read from the repository on 2026-12-14) or `real: false` (illustrative).
 * Media paths point at existing local files under runs/ (git-ignored). Nothing here is uploaded anywhere.
 * Sources: campaigns/{serhant-insidedeal,higgsfield-20vc}/manifest/campaign.json, runs/v35/prod/manifest.json, runs/v35/prod/recalibration_prod.json,
 *          runs/v35/REVIEW/verification.json, runs/v35/prod/render/P05/ep/clips/01_regret.srt, docs/29.
 */
window.APP = (() => {
  const MEDIA = '../../runs/v35/REVIEW/clips/';
  const THUMB = '../../runs/design-proto/thumbs/';
  const STRIP = '../../runs/design-proto/strip/';

  const campaigns = [
    { id: 'serhant', real: true, marketplace: 'Content Rewards', owner: 'ClipUp Official',
      name: 'The Inside Deal × Ryan Serhant', status: 'Accepting clips', joined: 'Owner states joined',
      observed: '2026-12-12', budgetTotal: 5000, budgetLeft: 3867, creators: 71,
      rate: 1.25, minViews: 2000, maxPerClip: 400, minPayout: 2.5, engagement: 0.8,
      platforms: ['TikTok', 'Instagram', 'YouTube'], notEligible: ['Facebook'],
      duration: 'Not stated (owner prefers ≥ 30 s)', music: 'Not stated', source: 'Episode 51:14, sha256 verified',
      rulesVersion: 'r2 · 2026-12-14 owner transcription', unknowns: ['Music / SFX permission', 'Watermark byte-match with official asset', 'Brief Google Doc not read by the system'],
      fit: 'Strong', fitWhy: 'Single-speaker interview, studio framing, engine already tuned (preset serhant-v4). 10 clips rendered.' },
    { id: 'higgsfield', real: true, marketplace: 'Content Rewards', owner: 'Clip Farm',
      name: 'Higgsfield AI × 20VC', status: 'Accepting clips', joined: 'Not stated',
      observed: '2026-12-12', budgetTotal: 4000, budgetLeft: 2040.51, creators: 355,
      rate: 1.0, minViews: null, maxPerClip: 350, minPayout: 1, engagement: 0.2,
      platforms: ['Instagram', 'YouTube'], notEligible: ['TikTok', 'Facebook'],
      duration: '30–60 s', music: 'Not stated', source: '75.7 min, 4K, acquired',
      rulesVersion: 'r1 · 2026-12-12 pasted brief', unknowns: ['Suggested-moments list not received', 'Payout reliability unverified'],
      fit: 'Moderate', fitWhy: 'Heavy competition (1,196 approved clips by 3 Dec); sponsor strip forces overlay avoidance.' },
    { id: 'ill-1', real: false, marketplace: 'Whop', owner: 'Northline Media',
      name: 'Northline founder interviews', status: 'Accepting clips', joined: 'No',
      observed: '2026-12-14', budgetTotal: 3000, budgetLeft: 2710, creators: 18,
      rate: 1.5, minViews: 5000, maxPerClip: 300, minPayout: 5, engagement: 1.0,
      platforms: ['TikTok', 'YouTube'], notEligible: ['Instagram', 'Facebook'],
      duration: '20–60 s', music: 'Licensed only', source: 'Not acquired',
      rulesVersion: 'r1 · imported from URL', unknowns: ['Source footage link'], fit: 'Unknown', fitWhy: 'No source on disk yet.' },
    { id: 'ill-2', real: false, marketplace: 'Manual import', owner: 'Brightwater Studio',
      name: 'Brightwater gaming highlights', status: 'Budget low', joined: 'No',
      observed: '2026-12-09', budgetTotal: 2000, budgetLeft: 140, creators: 212,
      rate: 0.8, minViews: 10000, maxPerClip: 150, minPayout: 8, engagement: 0.5,
      platforms: ['TikTok'], notEligible: ['Instagram', 'YouTube', 'Facebook'],
      duration: '15–30 s', music: 'Allowed', source: 'Not acquired',
      rulesVersion: 'r1 · pasted brief', unknowns: [], fit: 'Weak', fitWhy: 'Gameplay footage; engine tuned for talking heads. Budget nearly spent.' },
    { id: 'ill-3', real: false, marketplace: 'Content Rewards', owner: 'Halden Health',
      name: 'Halden longevity podcast', status: 'Info stale', joined: 'No',
      observed: '2026-11-28', budgetTotal: 6000, budgetLeft: null, creators: null,
      rate: 1.1, minViews: 1000, maxPerClip: 500, minPayout: 2, engagement: 0.8,
      platforms: ['Instagram', 'YouTube', 'TikTok'], notEligible: ['Facebook'],
      duration: 'Not stated', music: 'Not stated', source: 'Not acquired',
      rulesVersion: 'r1 · 16 days old', unknowns: ['Remaining budget', 'Medical-claim restrictions'], fit: 'Review', fitWhy: 'Interview format suits the engine; health claims need factual checks.' },
  ];

  // Ten production exports from runs/v35 (real). States beyond "awaiting review" are illustrative and flagged per clip.
  const clips = [
    { id: 'P05', real: true, headline: 'Regret what you did, not what you missed', dur: 39.03, src: [2935.07, 2974.33], speaker: 'Ryan Serhant',
      flags: ['Reviewer: opening unclear', 'Reviewer: ending incomplete'], mandatory: [], checks: true, state: 'review', stateReal: true,
      first: 'My brother-in-law is a surgical oncologist for breast cancer at Memorial Sloan Kettering.', last: 'that you went on to build.',
      versions: [{ v: 1, label: 'D10 diagnostic', file: 'D10_before.mp4', note: 'Headline over face; start at the advice line', real: true },
                 { v: 2, label: 'P05 production', file: 'P05.mp4', note: 'Top-reserve band; start one story earlier', real: true }] },
    { id: 'P08', real: true, headline: 'Unbridled confidence', dur: 33.0, src: [2419.94, 2455.21], speaker: 'Sam Schneider → Ryan Serhant',
      flags: ['Reviewer: opening unclear', 'Reviewer: ending incomplete'], mandatory: [], checks: true, state: 'review', stateReal: true,
      first: 'From your experience, from your life experience…', last: 'And if she wants to be nine years old today, be nine years old.' },
    { id: 'P06', real: true, headline: '2M viewers watched live weekly', dur: 39.7, src: [1625.15, 1666.73], speaker: 'Ryan Serhant',
      flags: ['Reviewer: ending incomplete'], mandatory: [], checks: true, state: 'review', stateReal: true,
      first: 'You’ve been quoted and you say that you’re not in the real estate business.', last: 'It was crazy and it was awesome.' },
    { id: 'P01', real: true, headline: 'PTO means you pay employees to not work', dur: 45.63, src: [946.64, 992.51], speaker: 'Ryan Serhant',
      flags: ['Reviewer: opening unclear', 'Reviewer: ending incomplete'], mandatory: [], checks: true, state: 'revise', stateReal: false,
      first: 'Um, I mean, being a CEO is not the same as being a top salesperson.', last: 'But I have to give you sick days ahead of time in an employee contract.' },
    { id: 'P02', real: true, headline: 'AI knows a kitchen renovation 5 years ago', dur: 45.3, src: [803.4, 848.88], speaker: 'Ryan Serhant',
      flags: ['Reviewer: opening unclear'], mandatory: [], checks: true, state: 'rendering', stateReal: false,
      first: 'What Simple does, and our AI agent is named Dot…', last: '…and you don’t have to do the work anymore.' },
    { id: 'P04', real: true, headline: 'Three recommendations required', dur: 34.13, src: [1531.58, 1566.32], speaker: 'Ryan Serhant',
      flags: ['Reviewer: ending incomplete'], mandatory: [], checks: true, state: 'approved', stateReal: false,
      first: 'We have pretty strict requirements.', last: 'Like you should stay where you are.' },
    { id: 'P03', real: true, headline: '20M watched our LA property tour', dur: 36.33, src: [1832.12, 1870.35], speaker: 'Ryan Serhant',
      flags: ['Reviewer: ending incomplete', 'Headline gap 36 px (smallest)'], mandatory: [], checks: true, state: 'review', stateReal: true,
      first: 'You know, we did a property tour in LA and 20 million people watched it.', last: 'because people had to buy things sight unseen.' },
    { id: 'P07', real: true, headline: 'No investor capital at first', dur: 33.0, src: [1139.55, 1172.81], speaker: 'Sam Schneider → Ryan Serhant',
      flags: ['Caption at chin 3.2–3.7 s (3 frames)', 'Reviewer: ending incomplete'], mandatory: [], checks: false, state: 'flagged', stateReal: true,
      first: 'So you bootstrapped the company for the first four years, was it?', last: 'I want to be the master and commander of my own universe.' },
    { id: 'S1', real: true, headline: 'Serhant AI real estate with bells & whistles', dur: 18.3, src: [2626.42, 2644.67], speaker: 'Ryan Serhant',
      flags: ['Under 30 s owner preference', 'Reviewer: ending incomplete'], mandatory: [], checks: true, state: 'review', stateReal: true,
      first: 'Where Compass was tech for real estate, Serhant is AI and real estate…', last: 'People are discovering real estate now more than they’re searching for it.' },
    { id: 'S2', real: true, headline: 'No investor capital at first', dur: 20.63, src: [1139.53, 1160.39], speaker: 'Sam Schneider → Ryan Serhant',
      flags: ['Under 30 s owner preference', 'Caption at chin 3.2–3.7 s'], mandatory: [], checks: false, state: 'rejected', stateReal: false,
      first: 'So you bootstrapped the company for the first four years, was it?', last: 'I just wanted to do it 100% by myself.' },
  ];

  // Real subtitle cues for P05 (runs/v35/prod/render/P05/ep/clips/01_regret-…srt)
  const transcriptP05 = [
    [0.10, 'My brother-in-law is a surgical oncologist for breast cancer at Memorial Sloan Kettering.'],
    [6.84, 'And his residency program, same thing.'],
    [9.46, 'You’re in surgery, you’re in trauma, you’re in plastics, you’re in pediatrics.'],
    [13.14, 'To see where are you going to fit the most, everyone should do that for three years.'],
    [18.24, 'Go into brokerage, go into development, go into lending, see what you like.'],
    [23.47, 'I’d rather regret the things I did than the things I never tried.'],
    [26.11, 'That is my best advice to anyone.'],
    [27.71, 'You’re never going to remember what you did when you’re 24.'],
    [31.25, 'It’s not going to matter.'],
    [32.57, 'What’s going to matter is what you didn’t do, what you didn’t learn, and how that didn’t affect the foundation that you went on to build.'],
  ];

  // Illustrative owner comments and the AI's structured interpretation (operations that exist in the plan's edit spec).
  const commentsP05 = [
    { real: false, at: 0.0, to: 6.8, text: 'Open on the advice instead. Start at "I’d rather regret" and keep the oncologist story out.',
      ops: [{ op: 'set_start', value: '23.47 s → source 2958.54', ok: true }], ai: 'Moves the start to a sentence boundary. Clip would be 15.8 s, under your 30 s preference.', warn: true },
    { real: false, at: 1.0, to: null, text: 'Make the headline punchier, keep it short.',
      ops: [{ op: 'set_headline', value: '3 options proposed, grounding-checked', ok: true }], ai: 'Proposes headlines grounded in the transcript; you pick one.' },
    { real: false, at: 26.1, to: 27.7, text: 'Add a subtle beat drop under "best advice".',
      ops: [{ op: 'add_music', value: 'Blocked: campaign music rules unknown', ok: false }], ai: 'Not applied. Music permission is unknown for this campaign.' },
  ];

  const jobs = [
    { real: true, id: 'v35-prod', name: 'Serhant production batch (preset serhant-v4)', state: 'Completed', stages: ['Plan', 'Render', 'Captions', 'Watermark', 'Export check', 'Visual check', 'Review page'], done: 7, note: '10 exports · export gate 10/10 · visual flags on P07, S2', when: '2026-12-14' },
    { real: false, id: 'rev-P02', name: 'Revision · P02 v3 (start +1 sentence, new headline)', state: 'Running', stages: ['Interpret', 'Validate ops', 'Render', 'Export check', 'Compare'], done: 2, note: 'Rendering on GPU · stage 3 of 5', when: 'now' },
    { real: false, id: 'hf-fresh', name: 'Higgsfield × 20VC · discover 12 clips', state: 'Queued', stages: ['Transcribe', 'Discover', 'Plan', 'Render', 'QA'], done: 0, note: 'Waiting for GPU (one GPU job at a time)', when: 'queued' },
    { real: false, id: 'import', name: 'Import brief · Northline founder interviews', state: 'Needs you', stages: ['Fetch', 'Extract', 'Confirm'], done: 2, note: '3 requirements ambiguous — confirm before production', when: '12 min ago' },
  ];

  const money = { real: true, received: 0, approved: 0, estimated: null, published: 0, note: 'Nothing has been published or submitted yet. Received revenue is $0.00.' };

  return { MEDIA, THUMB, STRIP, campaigns, clips, transcriptP05, commentsP05, jobs, money,
    stateName: { review: 'Awaiting review', flagged: 'Flagged', revise: 'Revision requested', rendering: 'Revising', approved: 'Approved v1', rejected: 'Rejected' },
    fmt: s => { const m = Math.floor(s / 60), r = (s - m * 60); return m + ':' + r.toFixed(1).padStart(4, '0'); },
    tc: s => { const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), r = Math.floor(s % 60); return (h ? h + ':' : '') + String(m).padStart(2, '0') + ':' + String(r).padStart(2, '0'); },
  };
})();
