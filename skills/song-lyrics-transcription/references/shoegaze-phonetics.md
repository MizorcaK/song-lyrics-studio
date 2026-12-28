# Shoegaze / Dream-Pop / Indie Vocal Phonetics Reference

Acoustic and phonetic calibration patterns distilled from heavy-reverb Japanese/English shoegaze & indie tracks (e.g., Clams, Wool Strings). Consult this reference during Stage 3 slow-down proofreading when lyrics are muffled, breathy, or filtered.

## 1. Breathy Onsets & Weak Initial Consonants
- Voiceless stops/fricatives (`h`, `k`, `s`, `t`, `f`) and weak vowels (`い`) often dissolve into the preceding syllable or reverb tail.
- **Check**: Count musical beats/morae before guessing words; use Track B (`highpass=850`) to reveal faint air bursts at word boundaries.

## 2. Compressed Sokuon (`っ`) & Flattened Long Vowels (`ー` / `えい` / `いい`)
- In faster or syncopated phrases, singers frequently glide through `っ` without a full glottal stop and compress long vowels into a single beat.
- Examples: `定義 (ていぎ)` → sounds like `てぎ`; `藍色 (あいいろ)` → `あいろ`; `言ったんだよ` → `いたんだよ`; `Happy` → `ハピ`; `SNOOPY` → `スヌピ`; `froggy` → `フォギ`.
- **Check**: Never rule out sokuon or long-vowel words solely because no silent stop is audible.

## 3. English Loanword / Phrase Vowelization
- English words sung by Japanese indie/shoegaze vocalists often drop weak final consonants (`d`, `t`, `s`) and soften liquids (`r`, `l`), making them sound like pure Japanese kana.
- Examples: `Irony` → `アイニ / アイアニ` (easily misheard as `愛に`); `high old time` → `ハイ・オン・タイム`.
- **Check**: When a phrase sounds like repetitive vowels or nonsensical kana, cross-check against the song title and English vocabulary.

## 4. Voiced/Voiceless Blur & Fricative Reverb Tails
- Soft nasalization and long hall reverb blur `g/k`, `d/t`, `z/s`, and stretch phrase-final fricatives (`ず`, `す`, `て`) into pure breathy tails.
- **Check**: Compare `Track A` (pitch/vowel contour) against `Track B` (high-frequency friction) and the **original mix slow-down** (to ensure Demucs did not strip the consonant).

## 5. Structural Symmetry & Repeated-Cycle Cross-Check
- Even under narrow-band Lo-Fi telephone filters (`800Hz–2.5kHz`) or heavy guitar wash, phrase lengths, rhymes, and parallel grammar are usually highly regular.
- **Check**: Always slice all repetitions of the same melody (e.g., A1 / A2 / A3 / A4) side by side — a consonant masked by a cymbal crash in A1 is often clearly exposed in A2 or A4.

## 6. FFmpeg Filter Chain Quick Reference

> Remember: FFmpeg's single `atempo` filter requires `>= 0.50`. Never pass `< 0.50` in one filter.

| Track | Purpose | FFmpeg `-af` Filter Chain |
| :--- | :--- | :--- |
| **Track A** | Vowels, melody & beat count | `highpass=f=180,lowpass=f=6500,equalizer=f=2800:width_type=h:width=1200:g=5,dynaudnorm,atempo=0.60` |
| **Track B** | Breathy consonants & phrase endings | `highpass=f=850,equalizer=f=2700:width_type=h:width=1000:g=6.5,equalizer=f=4900:width_type=h:width=1600:g=6.5,dynaudnorm,atempo=0.55` |
| **Track C** | Narrow-band Lo-Fi / mid-consonant presence | `highpass=f=450,lowpass=f=5200,equalizer=f=1800:width_type=h:width=900:g=5,equalizer=f=3400:width_type=h:width=1200:g=6,dynaudnorm,atempo=0.52` |
| **Orig Slow** | Check for Demucs separation artifacts | `dynaudnorm,atempo=0.55` |
