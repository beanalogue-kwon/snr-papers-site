# S&R Lab — Publications (papers.beanalogue.com)

The lab's publication app (237 papers: search, index/role/year filters, abstracts,
one-minute video summaries, admin entry via the Apps Script API). Deployed from
this repository to **https://papers.beanalogue.com** on Cloudflare Pages.

- Source of truth: the `SNR_Publications_DB` Google Sheet. `papers.json` is a
  static snapshot rebuilt daily at 07:40 KST by `.github/workflows/sync-content.yml`
  (`_src/sync_content.py --app`); the app prefers the live sheet and falls back to
  this file.
- Topics (주제): `_src/topic_rules.py` is the single source of truth — canonical
  topic list, legacy-label aliases (`AI·디지털치료제`→`AI·디지털헬스`,
  `노인·치매`→`뇌신경·인지·치매`), keyword rules for multi-label tagging, and the
  hand-verified overrides. `index.html` mirrors the same rules in JS so the live
  sheet CSV refresh produces identical tags to `papers.json`.
- PWA: `manifest.webmanifest` (`id`, `start_url`, `scope` = `/`) and `sw.js`.
- Shares the brand boot intro (`boot.js`, `shell.css`) with https://beanalogue.com.
- The previous GitHub Pages copy (`beanalogue-kwon/snr-publications`) is left
  untouched.
