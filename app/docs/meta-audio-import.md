# Meta Sound Collection file import

In Assets > Music, open **Import a Meta Sound Collection track**. Download the recording from [Meta Sound Collection](https://www.facebook.com/sound/collection/) after accepting [Meta's terms](https://www.facebook.com/sound/collection/terms) yourself. Choose its local audio file and enter the track title, artist, and official download link or its track ID. Confirm the authorized source; only mark instrumental if the recording has no vocals/lyrics.

Meta may label an audio-only recording as an MP4. The app validates that it contains audio and no video, then stores it as an M4A. The upload is local to the app. It validates audio, stores a managed copy and hash, keeps the original file, and registers the track as Instagram/Facebook only. The library shows the source and the license. The render worker refuses other or unknown destinations; the posting-package check independently rechecks the baked track. Confirm the asset record and record campaign permission before a new exact version can be handed off for posting. No posting is automated. This workflow does not synchronize Instagram's audio picker and does not rip/download a pasted link.

First real track candidate: **Big Wave (Instrumental)** by **bbox**, Electronic / Fast, 2:59 in the official catalog; source ID **2542121732836270**. As of December 15, 2026, download requires first-time acceptance of Meta terms. The test uses a generated tone, not the song.

This checkout is separate from the currently running owner app. No migrations or changes to the owner's active database are needed for this feature.

## Open Sound Collection and auto-add

From **Assets > Music** (songs) or **Assets > Sound effects** (effects), click **Open Sound Collection**. The tab opens separately and the Assets tab checks for new finished audio in the default Windows Downloads folder for 15 minutes. Click the official Download button on Meta and return to Assets. The app requires Windows browser provenance on the file: the official download URL or an actual Meta CDN download with the Sound Collection page as referrer. It ignores pre-existing audio and unrelated/untagged files and never reads browser sessions, cookies, or history. A different browser downloads directory or missing origin mark requires manual import. The watch can be stopped from Assets. It does not grant campaign clearance. Owners can confirm imported music is instrumental under Rights and licence.

**Delete** with its confirmation removes a record from every library filter and from new editing picks. This is not disk deletion: source downloads, managed copies, existing rendered clips, recorded versions, and rights history stay intact. Use **Archive** when you want an item hidden but easily restorable.

The browser acceptance check opens a simulated official tab, writes an actual Windows download-origin stream to a generated WAV, verifies auto-import and playback, and checks the confirmed delete keeps the source file. The live origin mark must still be verified with a real Meta download.
