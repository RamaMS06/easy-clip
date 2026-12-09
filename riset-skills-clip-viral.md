# Riset Skills: Potong Clip Podcast / Live Stream yang Berpotensi Viral

Tanggal riset: 2026-12-06

## A. Skills yang SUDAH terpasang di Claude kamu (siap pakai)

| Skill | Fungsi | Dipakai untuk |
|---|---|---|
| `social-media-skills:opus-clip` | Pipeline OpusClip (CLIPS: Choose, Let AI find, Inspect, Polish, Ship). Skor virality = triage, bukan kebenaran; rencanakan ~40% klip dibuang; 1 kredit = 1 menit video sumber, jadi trim dulu | Tahap potong massal dari podcast/VOD |
| `social-media-skills:captions-and-clipping` | Kerangka CLIP: pilih momen, reframe 9:16, caption word-by-word, export bersih tanpa watermark | Aturan umum clipping |
| `social-media-skills:podcast-and-audiograms` | Kerangka WAVES: pilih 5-8 momen per episode dari lonjakan retensi + transkrip, hook 3 detik, CTA yang memberi alasan nonton episode penuh | Podcast |
| `social-media-skills:livestream-and-realtime` | Kerangka STAGE: rencana, promosi, siaran, lalu repurpose rekaman jadi klip | Live stream / VOD |
| `social-media-skills:hook-writer` | 5-10 kandidat hook dengan mekanisme berbeda, di-score, pilih 1-2 | 3 detik pertama klip |
| `social-media-skills:viral-reverse-engineering` | Bedah klip viral: cari mekanisme (bukan permukaan), uji counterfactual, cek replicability | Belajar dari klip yang sudah viral |
| `social-media-skills:youtube-shorts`, `tiktok-script`, `reels-script`, `short-form-video-script` | Struktur retensi per platform | Naskah / QA klip |
| `social-media-skills:capcut`, `descript`, `thumbnail-design` | Polish editing, edit podcast panjang, cover | Finishing |
| `remotion:remotion-captions` | Caption animasi di Remotion | Render caption custom |

## B. Skills open-source dari GitHub (belum terpasang, kandidat tambahan)

| Skill | Cara kerja | Kebutuhan | Catatan |
|---|---|---|---|
| **claude-shorts** (AgriciDaniel) | 10 langkah: faster-whisper, Claude menilai 8-12 kandidat, kamu pilih, snap ke batas kata, FFmpeg, render Remotion 1080x1920. Scoring 5 dimensi: hook 0.30, koherensi 0.25, emosi 0.20, kepadatan nilai 0.15, payoff 0.10 (ambang 60). Reframe wajah (MediaPipe), caption karaoke 3 gaya | FFmpeg, Python 3.10+, Node 18+, Remotion. GPU NVIDIA opsional. **Di Windows harus lewat WSL 2** | MIT, ~724 bintang. Paling lengkap dan paling transparan scoring-nya |
| **clipify** (louisedesadeleer) | Whisper, pindai punchline / reversal / jeda canggung / audio peak, 3-5 kandidat, reframe, subtitle word-by-word | ffmpeg, Whisper, Python + numpy. Windows: Git Bash/MSYS2, bukan PowerShell | MIT, lokal tanpa cloud. Bobot scoring tidak ada di README |
| **clips-machine** (mayank8290) | Input URL YouTube/TikTok/X/Twitch atau file, skor 1-100 dari 6 sinyal (hook, puncak emosi, quotable, kontroversial, fakta mengejutkan, saran actionable), 5 gaya caption (hormozi, minimal, karaoke, news, meme) | ffmpeg, yt-dlp, whisper-cpp | Lisensi tidak jelas; sumber ringkasan pihak ketiga, bukan SKILL.md asli. Satu-satunya yang menangani URL / VOD Twitch langsung |
| **OpusClip plugin** `opusclip@opus-skills` | Klip + caption + jadwal lewat API | API key, status beta, video diproses di server mereka | Klaim vendor |
| **Vizard** (skill zip) | Cari momen viral dari URL lalu publish | API key | Isi skill belum diperiksa; key ditempel di chat itu berisiko |
| **video-use**, **ffmpeg-skill** | Potong filler/jeda; 42 tool FFmpeg lokal | ElevenLabs (video-use); tanpa key (ffmpeg-skill) | "Highlights" ffmpeg-skill hanya proxy loudness/durasi, bukan viral scoring |
| **goose-skills/video-clipper** | Tidak diketahui | - | Halaman Tessl mengembalikan HTTP 410; belum diverifikasi |

## C. Tool SaaS pendamping (bukan skill)
OpusClip (paling terkenal, ClipAnything), Restream Clips (bisa klip saat live), StreamYard ("Clip that" saat rekam), Podsqueeze (berbasis chapter), Submagic (caption animasi terbaik, batas durasi sumber), CapCut (editor manual gratis).

## D. Temuan jujur
1. Skor virality dari tool mana pun adalah **petunjuk**, bukan jaminan. Klip skor 40 bisa mengalahkan skor 85. Rencanakan buang ~40%, dan ~70% perlu dibersihkan manual.
2. Yang benar-benar menggerakkan viral adalah **hook 3 detik + pemicu share** (hook-writer + viral-reverse-engineering), bukan sekadar memotong.
3. Untuk podcast, pilih momen berdasarkan **lonjakan retensi** (Spotify/YouTube Studio) + transkrip, bukan hanya skor AI.
4. Kualitas klip: berdiri sendiri tanpa konteks, adil terhadap pembicara (jangan dipotong sampai maknanya berubah), caption dicek manual, ekspor tanpa watermark platform lain.
5. Sebagian besar artikel perbandingan tool berasal dari vendor (opus.pro, restream, streamyard) dan bias ke produknya sendiri.

## E. Saran stack
- **Gratis + lokal**: claude-shorts (via WSL 2) atau clipify, plus `hook-writer` untuk menulis ulang hook, plus `viral-reverse-engineering` untuk belajar dari klip viral di niche kamu.
- **Cepat + SaaS**: OpusClip untuk potong massal, lalu Submagic/CapCut untuk polish, lalu skill `podcast-and-audiograms` / `livestream-and-realtime` untuk strategi CTA dan jadwal.
- **Live stream**: Restream/StreamYard untuk tandai momen saat siaran, lalu proses VOD dengan clips-machine atau OpusClip.

## F. Keamanan sebelum install skill pihak ketiga
Baca SKILL.md dan skrip `setup.sh` / `install.sh` sebelum menjalankan. Jangan tempel API key di chat. clips-machine diinstal lewat `curl` ke SKILL.md, jadi periksa isinya dulu.
