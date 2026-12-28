---
name: song-lyrics-transcription
description: >-
  End-to-end audio lyric transcription, multi-track slow-down acoustic proofreading,
  and bilingual formatting workflow for Japanese and English songs (especially
  indie, shoegaze, dream-pop, and folk tracks with heavy reverb or no official lyrics).
  Use when the user provides a NetEase Cloud Music URL, local audio file, or asks
  to transcribe, refine, or cross-audit song lyrics into .txt, .lrc, and chat output.
---

# Song Lyrics Transcription & Acoustic Proofreading

## Environment & Constraints

- **Helper CLI**: [audio_prep.py](./scripts/audio_prep.py) (subcommands: `resolve`, `separate`, `slice-slow`, `validate`). Resolve its full path relative to this `SKILL.md` directory.
- **Python interpreter** (resolve in order):
  1. `$SONG_LYRICS_PYTHON` environment variable if set.
  2. Local virtual environment in the workspace: `./.venv` or `./jp_lyrics_tool/.venv` (`Scripts/python.exe` on Windows, `bin/python` on macOS/Linux).
  3. `python` / `python3` on `PATH` (with `requirements.txt` installed).
- **Demucs model resolution**:
  1. `--checkpoint <path>` flag or `$SONG_LYRICS_CHECKPOINT` env var (offline `.safetensors` file).
  2. Local fallback `./jp_lyrics_tool/models/htdemucs/955717e8.safetensors` if present under the workspace.
  3. Otherwise automatically downloads and caches `--model htdemucs` via HuggingFace Hub.
- **FFmpeg**: Resolved automatically via `shutil.which("ffmpeg")` or `imageio_ffmpeg.get_ffmpeg_exe()`.
- **Default output folder**: `<workspace>/jp_lyrics_tool/output/<Artist - Title>/` if `jp_lyrics_tool/output` already exists, otherwise `<workspace>/lyrics_output/<Artist - Title>/`.
- **Shell hygiene**: On Windows PowerShell 5.1, use `;` instead of `&&` or `||`.
- **Progress reporting**: For any command expected to run `>60s`, set `NotificationTimeoutSeconds: 60` and report progress every 1 minute.
- **Metadata hygiene**: Leave author/modifier metadata blank on any generated rich documents.

Example variable setup (PowerShell):

```powershell
$py = if ($env:SONG_LYRICS_PYTHON) { $env:SONG_LYRICS_PYTHON }
      elseif (Test-Path ".\jp_lyrics_tool\.venv\Scripts\python.exe") { ".\jp_lyrics_tool\.venv\Scripts\python.exe" }
      elseif (Test-Path ".\.venv\Scripts\python.exe") { ".\.venv\Scripts\python.exe" }
      else { "python" }
$cli = "<path-to-this-skill>/scripts/audio_prep.py"
```

---

## Stage 1: Source Resolution & Official Lyrics Check

1. **NetEase Cloud Music URL / ID**:
   ```powershell
   & $py $cli resolve --url "<netease_url>" --download-dir "<workspace>"
   ```
   Returns JSON with `id`, `title`, `artists`, `album`, `filename`, `mp3_path`, `has_netease_lrc`, and `lrc_preview`. Reuses the local MP3 if it already exists.
2. **Online lyrics check**: Run `search_web` for official lyrics.
   - **Caveat**: Web results for obscure indie/shoegaze albums often falsely label vocal tracks as instrumental. Never trust an "instrumental" claim without running Stage 2.

---

## Stage 2: Local GPU Vocal Separation (`htdemucs`) & RMS Scan

```powershell
& $py $cli separate --input "<workspace>\<Artist - Title>.mp3" --out-dir "<out_dir>"
```

Pass `--checkpoint <safetensors>` (or set `$SONG_LYRICS_CHECKPOINT`) to use a specific offline checkpoint, or `--model htdemucs` to load from HuggingFace Hub cache.

What this runs:
1. Reuses `<Artist - Title>_vocals.wav` if present and non-empty (pass `--force` to rerun).
2. Normalizes input to `44100 Hz` stereo WAV, separates on `cuda` (fallback `cpu`) with `shifts=2, split=True, overlap=0.25`, and saves PCM_16 `*_vocals.wav`.
3. Computes 1-second RMS windows (`>0.006` threshold, merge gaps `<=6s`) and emits `duration_sec`, `peak_1s_rms`, and `active_segments`.
4. Cuts Pass-1 Track A enhanced slices (`~45s`, `2s` overlap, `128k` MP3) into `slices_p1/P1_01.mp3...`.

---

## Stage 3: Multi-Pass Acoustic Listening & Proofreading

1. **Pass-1 Listening**:
   - Call `read_file` on `slices_p1/*.mp3` in parallel batches of **2–4 audio slices per turn**.
   - Map song structure (Intro, Verse/A1–A4, Chorus, Interlude, Outro, wordless vocalise) and draft initial lyrics + rough timestamps.
2. **Pass-2 Multi-Track Slow-Down Proofreading (`slices_p2/` & `slices_zoom/`)**:
   - For ambiguous, breathy, heavily reverbed, or disputed lines, cut focused `8–20s` slow-down clips (`atempo >= 0.50` enforced):
     ```powershell
     & $py $cli slice-slow --vocals "<vocals.wav>" --orig "<orig.mp3>" --start 40 --end 56 --name "P2_A1" --out-dir "<out_dir>\slices_p2" --tracks "A,B,C,orig"
     ```
   - Track profiles (default tempos): `A` (`0.60x`, vowels/beat count), `B` (`0.55x`, breathy consonants/endings), `C` (`0.52x`, Lo-Fi mid-consonant presence), `orig` (`0.55x`, separation artifact check). Override with `--tempo <>=0.50>` if needed.
   - For shoegaze / dream-pop / Clams phonetic calibration rules (breathy onsets, compressed sokuon/long vowels, English vowelization, symmetric phrasing), consult [Shoegaze Phonetics Reference](./references/shoegaze-phonetics.md).
3. **Accuracy & Honesty Policy**:
   - Cross-check repeated sections (e.g., A1 vs. A2 vs. A3 vs. A4) to resolve muffled syllables.
   - For minor ambiguities, select the highest-probability reading and link the slow-down slice so the user can verify.
   - **Never fabricate** completely washed-out lyrics; mark genuinely unrecoverable passages honestly with `※` and document what phonemes are actually audible.

---

## Stage 4: Deliverables & Verification

Write both files (UTF-8, no BOM) under `<out_dir>`:

1. **`<Artist - Title>_lyrics.txt`**:
   - Header: `<Artist> - <Title>` (and album if known).
   - **Japanese songs**: Include `【日文歌词】`, `【假名注音】`, and `【中文翻译】` sections separated by `---`.
   - **English songs**: Clean original lyrics (plus optional notes if any `※` uncertain lines exist).
2. **`<Artist - Title>_refined.lrc`**:
   - Metadata tags: `[ti:<Title>]`, `[ar:<Artist>]`, `[al:<Album>]`.
   - Timed cues `[mm:ss.xx]<lyric line>` (strictly monotonically increasing, all within track duration).
3. **Validation check**:
   ```powershell
   & $py $cli validate --txt "<lyrics.txt>" --lrc "<refined.lrc>" --duration <duration_sec>
   ```
   Expect `"ok": true` and exit code `0`.

---

## Stage 5: Chat Output Format (Strict)

1. **Bilingual Lyrics Blockquote**:
   - Always render lyrics + Chinese translation inside a **Markdown blockquote (`>`)**.
   - Place each original lyric line and its Chinese translation on the **same line**, separated by a single space.
   - Separate each line with a blank `>` line.
   - **Never** include `[mm:ss.xx]` timestamps, bold time prefixes, or `*(间奏)*` markers inside the blockquote (timestamps belong exclusively in `_refined.lrc`).

   Example:
   ```markdown
   > One, two, three, if I come 一、二、三，如果我到来
   >
   > Close your eyes and wait for the something that may be 闭上双眼，等待那或许会发生的一切
   ```

2. **Japanese Hiragana**: When the song is Japanese (or when requested), provide the hiragana reading cleanly below or in `_lyrics.txt` without breaking the bilingual blockquote layout.
3. **Clickable File Links**: Provide `file:///` links (forward slashes, `%20` for spaces) to `_lyrics.txt`, `_refined.lrc`, and any key slow-down proofread slices for uncertain lines.

---

## Cross-Audit & Refinement Mode

When the user supplies an external transcription (e.g., from another model or listener) or questions a specific timestamp/line:
1. Reuse existing `*_vocals.wav` and original MP3.
2. Run `slice-slow` with `--tracks "A,B,C,orig"` and `--tempo 0.52` (or `0.50`) covering all disputed timestamps and their repeated counterparts.
3. Listen without bias, compare phoneme-by-phoneme against both versions, and report a concise comparison table with confidence levels and clickable slice links.
4. Update `_lyrics.txt` and `_refined.lrc`, re-run `validate`, once confirmed (or directly if the user explicitly asks to update).
