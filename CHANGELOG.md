# Changelog

Every change to VECTOR (bromigos-vector), release by release: the technical log, made from the
commit subjects by git-cliff when bromigOS prepares a release (bromigOS docs/release.md).
VECTOR is released with bromigOS: the same version, tagged together.

This repository's history starts at 0.1.2. The commits before it, which the links in the
0.1.2 section and below name, are in the archive, `bromigos-org/vector-archive`.

<!-- releases: tools/release/release.py adds each release below this line, newest first -->

## [0.1.10] - 2026-12-30
<!-- release: 0.1.10-rc4 -->

Release candidate v0.1.10-rc4.

Since v0.1.9. Released with bromigOS 0.1.10 (its notes: bromigOS's manual, What's new).

### Added

- VECTOR starts at login and comes back after a crash (bromigos-vector.service) (#60) ([f760fdf](https://github.com/bromigos-org/vector/commit/f760fdf7e61e5131c3a8ef4d5f925ebc78dfe421))
- Memory corrections, a nightly view of the memories corrected in the last day (#35) (#67) ([db1cd3a](https://github.com/bromigos-org/vector/commit/db1cd3afc1638e20e75d1bd3ffe8257a10b1faa5))

### Docs

- docs: explain how memory corrections preserve original quotes (#69) ([a6663fb](https://github.com/bromigos-org/vector/commit/a6663fb1f581637867728db08c1ed3fc66194e40))

### Other

- Keep VECTOR's draft check to the owner's exact request (#59) ([558f2f3](https://github.com/bromigos-org/vector/commit/558f2f3f1c85535447fbb27182690818d2d5dd39))
- Recall the correction in place of a note corrected once (#61) (#62) ([9535d8c](https://github.com/bromigos-org/vector/commit/9535d8c90d00ebcd44239bbf272cec7d6a6d2d56))
- CI: run the memory corrections and draft scope tests offline (BROMI-426, BROMI-2674) (#63) ([1555031](https://github.com/bromigos-org/vector/commit/15550313a98c2b979b485fdfc7c293afa166d9f5))
- Keep a corrected memory's original quote, linked both ways (#34) (#64) ([e4d5308](https://github.com/bromigos-org/vector/commit/e4d53088031fa14dbbd47cd114fa689ad9c42481))
- Shift: "show me GS-12" opens one session on a screen, and changes nothing (BROMI-989) (#65) ([c4d6303](https://github.com/bromigos-org/vector/commit/c4d6303a3087a362fcf649dbe3381ca20b46da54))
- CI: Arch from GHCR, not Docker Hub; a check that every CI image pulls (#66) ([d473337](https://github.com/bromigos-org/vector/commit/d473337350c1fbe49f64aa307ac307089fce0eff))
- VECTOR explains a burst of lab alarms once, and names himself at the gateway (#72) ([fdfde96](https://github.com/bromigos-org/vector/commit/fdfde96cdcd1d8db7dd4a7e9190bd7f794f4fb82))
- media: the console picture is fresh again, checked against a new render of the current code (#74) ([4d34f88](https://github.com/bromigos-org/vector/commit/4d34f88263192b4440192fa9ce0d761b1e2f02a5))
- README: explain that VECTOR gives a burst of lab alarms one explanation (#76) ([800c9f6](https://github.com/bromigos-org/vector/commit/800c9f6686afcef0987bccd055dcfd1fb737842d))
- README: give each diagram a caption that asks and answers one question (#78) ([cc30681](https://github.com/bromigos-org/vector/commit/cc306817481419a1ad830966077a08807655590c))
- Document automatic VECTOR service restarts after upgrades (#82) ([b561c01](https://github.com/bromigos-org/vector/commit/b561c01107321d3dd7f1f7d5cd19846e3eb05a2d))
- Explain how VECTOR identifies itself at the model gateway (#84) ([a7d1ea8](https://github.com/bromigos-org/vector/commit/a7d1ea87a4db11f9455b77d0505cece0da0732fb))
- Show me a ticket: the event feed carries its state and its pull request's link (#86) ([a11c5c0](https://github.com/bromigos-org/vector/commit/a11c5c04df2eb63ef46c2ff4ec3a693b605cd891))
- Test that the draft scope check reads the whole draft, with no item cutoff (#89) ([6666f08](https://github.com/bromigos-org/vector/commit/6666f08c0ec0483a0d13613e5beacd60e3904e9f))
- Let owners confirm paraphrased and multi-part VECTOR drafts (#85) ([dfbc53f](https://github.com/bromigos-org/vector/commit/dfbc53f5f7455600cd2f8749ff7e71b01efd13a2))
- Flag rules in the coordinator's memory that have no company copy after a day (#92) ([0024998](https://github.com/bromigos-org/vector/commit/0024998adf743e5c1a127ae4f70ad9cc8b8dcc8f))
- Show all three VECTOR diagrams inline with numbered captions (#94) ([7a8b481](https://github.com/bromigos-org/vector/commit/7a8b4816523e2cb1e902a85c0c18d6dd627243f9))
- Queued work goes to the lead without making Sir wait for its answer (#98) ([7462abc](https://github.com/bromigos-org/vector/commit/7462abc47abb6524ec6c61815b9053e526be10c9))
- Let VECTOR's desktop console file tracker items when asked (file_item intent) (#100) ([df4ec15](https://github.com/bromigos-org/vector/commit/df4ec15e4619e6ed8d430772b9a621b2c6087448))
- In a call, VECTOR's holo projector shows the ticket he shows, with its state and PR link (#109) ([658aaee](https://github.com/bromigos-org/vector/commit/658aaeebfbad7de2a24c7be22c6e0de4133727a2))
- Tell an edited memory note from a replaced one (#112) ([7e0f75c](https://github.com/bromigos-org/vector/commit/7e0f75c17197c4e03184ba297d8d8721740a0ea2))
- VECTOR moves a draft's extras to suggestions instead of filing them (#114) ([cb2b8df](https://github.com/bromigos-org/vector/commit/cb2b8df5309f72b51a04059d5a3b4a621c6dee8d))

## [0.1.9] - 2026-12-14
<!-- release: 0.1.9 -->

Since v0.1.8. Released with bromigOS 0.1.9 (its notes: bromigOS's manual, What's new).

### Added

- Bromigos update restarts VECTOR's user services after an upgrade (BROMI-1717) (#50) ([d0a6f0c](https://github.com/bromigos-org/vector/commit/d0a6f0c5136019aece9ec6051961f251425cce01))

### Other

- VECTOR's LAN tool server behind the lab's TLS front door (BROMI-1668) (#49) ([0bc56ff](https://github.com/bromigos-org/vector/commit/0bc56ff1d7bc01f0fc5ef397be868289b53d25c6))
- VECTOR's MCP servers: 2026-07-28 beside the older protocol, reviewed hints on every act tool (BROMI-1667) (#48) ([f7b6473](https://github.com/bromigos-org/vector/commit/f7b647345f664a21cea55c07b4bc562bd0a0ee67))
- Protect VECTOR's memory-version code and test (#51) ([d575000](https://github.com/bromigos-org/vector/commit/d575000b0234d107c42682cfcd5e808026c1354f))
- packages: build and check bromigos-vector on pull requests, publish nothing (GS-235, #40) (#54) ([8b6a0eb](https://github.com/bromigos-org/vector/commit/8b6a0ebf557205f7b27c25c39b61ecc5edc301bc))
- VECTOR's LAN tool server learns the lab's front door by itself (BROMI-1668) (#55) ([1e427b2](https://github.com/bromigos-org/vector/commit/1e427b27b5b667d328cfce3474540f384aaca187))

## [0.1.8] - 2026-12-06
<!-- release: 0.1.8 -->

Since v0.1.7. Released with bromigOS 0.1.8 (its notes: bromigOS's manual, What's new).

### Added

- Memory consolidate writes a new version of VECTOR's memory; memory use N undoes it (#38) ([8f765b7](https://github.com/bromigos-org/vector/commit/8f765b79a05d64e4cc84d1e3fd14c6d53ffb902a))

### Other

- Offline tests: VECTOR's memory versions on every pull request (BROMI-620, BROMI-431) (#41) ([5323ddc](https://github.com/bromigos-org/vector/commit/5323ddcb97bdd22c380c390be0e744b97f3c1508))
- Record the evidence missing from the memory correction attempt (#44) ([8e496c7](https://github.com/bromigos-org/vector/commit/8e496c723889842f90c0e839298a7c52fd8a11db))
- CI: re-run, once, a job whose lab runner was stopped (BROMI-1244) (#46) ([caea2d8](https://github.com/bromigos-org/vector/commit/caea2d8b5c752c6296a84d6fb2a07b0d4afba7dc))

## [0.1.7] - 2026-12-01
<!-- release: 0.1.7-rc2 -->

Release candidate v0.1.7-rc2.

Since v0.1.6. Released with bromigOS 0.1.7 (its notes: bromigOS's manual, What's new).

### Added

- VECTOR runs the shift: what the ghosts are doing, controls by voice and chat, the lead once, "did you call X?" from the log (#18) ([007ac7b](https://github.com/bromigos-org/vector/commit/007ac7b8731ee643e612fe1686c3039a386fe10a))
- VECTOR reads the ghosts' requests aloud; reserved ones go to your phone, and he never answers (#19) ([9868dd0](https://github.com/bromigos-org/vector/commit/9868dd08ff880812410afb1e3c1f37bda6acb1d0))

### Docs

- docs: three diagrams of how VECTOR fits together, drawn from text (#20) ([e74ca96](https://github.com/bromigos-org/vector/commit/e74ca9674d9daf666946dd7772241d273a345c7e))
- docs: the README names the current release, v0.1.6-rc1 (#22) ([4febf22](https://github.com/bromigos-org/vector/commit/4febf2224d1779ff7cac81c26de57faaad2c3a71))
- docs: the README points to the releases page and the changelog, not one version (#29) ([484bb32](https://github.com/bromigos-org/vector/commit/484bb32503d4d450991176df62f64660037f1c4e))

### Other

- media: VECTOR's README picture re-drawn, and a media list (#23) ([c3d9ec3](https://github.com/bromigos-org/vector/commit/c3d9ec36247b346776f6ededf05514caf4521517))
- main watch: skip a workflow that only runs when another calls it (#25) ([22a5ef6](https://github.com/bromigos-org/vector/commit/22a5ef656b1ead35ee5f28d35931e7be0eca8f4e))

## [0.1.6] - 2026-11-28
<!-- release: 0.1.6-rc1 -->

Release candidate v0.1.6-rc1.

Since v0.1.5. Released with bromigOS 0.1.6 (its notes: bromigOS's manual, What's new).

### Added

- The local voice — Qwen3-TTS 0.6B on the NVIDIA card, Parakeet on the processor, out of the way of games (#13) ([b150244](https://github.com/bromigos-org/vector/commit/b15024412e0b0f6db403c199f70668a557867398))
- Guard: VECTOR's terminal may read the lab's agent tasks (bromigos lab tasks) (#16) ([e466097](https://github.com/bromigos-org/vector/commit/e466097bf57015a54a441faa39ec18c09905ea2f))

### Fixed

- Docs_search with repo "dotfiles" searches the dotfiles (#10) ([8c1cd6f](https://github.com/bromigos-org/vector/commit/8c1cd6ff130451ea456dd2d70224b51998c7c63f))
- Test-media checks the MCP lists wherever it runs, CI included (#11) ([cced7e6](https://github.com/bromigos-org/vector/commit/cced7e62c726285f49c94738639d87e816576ae1))
- Packages build again (launcher entry keyword) (#14) ([6601d93](https://github.com/bromigos-org/vector/commit/6601d93c51405c8e271242cf6731cf41abf00cdb))

### Docs

- docs: the repository is public, and test-shell.py isn't an offline test (#12) ([f459a3a](https://github.com/bromigos-org/vector/commit/f459a3a9adddd2860c130b8b4f25db9fa3e6d11d))

## [0.1.5] - 2026-11-08
<!-- release: 0.1.5 -->

Since v0.1.4. Released with bromigOS 0.1.5 (its notes: bromigOS's manual, What's new).

No changes.

## [0.1.4] - 2026-11-01
<!-- release: 0.1.4-rc1 -->

Release candidate v0.1.4-rc1.

Since v0.1.3. Released with bromigOS 0.1.4 (its notes: bromigOS's manual, What's new).

### VECTOR

- holo: the holo projector (holo/projector.py), drawn beside his portrait in one stream over shared memory (portrait.py version 2) ([62ce950](https://github.com/bromigos-org/vector/commit/62ce950e76c0f6ae7d5230d711c0780cbbccb9d9))

### Docs

- docs: VECTOR in Field Kit's terminal (bromigOS Field Kit and Server reuse the persona and the switch) ([f197689](https://github.com/bromigos-org/vector/commit/f19768940ee7e8ec43867247dafc91f468b4e15f))

### Other

- portrait: he speaks with his real voice (`voice`), and projector contacts can talk ([119688a](https://github.com/bromigos-org/vector/commit/119688a43b7311d360c28fa2c7ad6c0642766c12))
- tools: cast to the house's screens (tv_cast_targets, tv_cast, tv_cast_control, tv_cast_handback) ([ca5468e](https://github.com/bromigos-org/vector/commit/ca5468e1387596f03bffa121091cc99c9366bdcb))
- sandbox: a private runtime folder for his terminal, read-only views of systemd, logind and Hyprland, and Docker's, X's, tmux's and herdr's sockets masked (#4) ([247ae6b](https://github.com/bromigos-org/vector/commit/247ae6b112cf76c2e7c37cb966aff17882ce004c))
- create: the homelab's image models are the Apache-2.0 Qwen pair; licence warnings reach him ([1905cdd](https://github.com/bromigos-org/vector/commit/1905cdd968079b19eb2035bf4a930929c490ff5a))

## [0.1.3] - 2026-10-26
<!-- release: 0.1.3-rc1 -->

Release candidate v0.1.3-rc1.

Since v0.1.2. Released with bromigOS 0.1.3 (its notes: bromigOS's manual, What's new).

### Changed

- Pr_merge never merges a homelab PR until its `validate` check has passed (REQUIRED_CHECKS); a missing check is waited for, not the 150 s "no CI" grace, since Argo CD deploys whatever lands on master ([285835c](https://github.com/bromigos-org/vector/commit/285835cc3f929b4ec51a2a232c87624ac56c936a))
- VECTOR's dotfiles clone uses his public_repo token; the org's repos his fine-grained one (bromigodev's all-scope token is out of his sandbox) ([b79de0b](https://github.com/bromigos-org/vector/commit/b79de0b3d82444201aea9e71b9ea1821dbe339b2))

### VECTOR

- holo: the transcript ends above the input box, however tall it grows, instead of at a fixed 78 px that the box covered ([247ba80](https://github.com/bromigos-org/vector/commit/247ba8099a67a18957696e9a30ac00169b3bf741))

### Docs

- docs: CONTRIBUTING.md (build, test, commit style, how his safety rules affect a change) and CODE_OF_CONDUCT.md (Contributor Covenant 2.1, contact@bromigos.org), linked from the README ([e5f819e](https://github.com/bromigos-org/vector/commit/e5f819ec3c401867d90715d199d62290a0597ee8))
- docs: the secrets command is `bromigos secrets sync` ([934776c](https://github.com/bromigos-org/vector/commit/934776c8a029952bea43247417466a582a30a21f))

### Packaging and CI

- packaging: copy each channel to the private Cloud Storage mirror too, like bromigOS's publish.sh ([141b492](https://github.com/bromigos-org/vector/commit/141b492a9125527d6cc113d5ca745b56ecb7c96b))
- packaging: the public mirror is a Cloudflare R2 bucket (PKGS_PUBLIC_*), like bromigOS's publish.sh ([fc71354](https://github.com/bromigos-org/vector/commit/fc71354fc72253cd0b83836ec00241cd1e1e7fcc))
- packaging: the public mirror leaves out 1password, as bromigOS's publish.sh does ([b284266](https://github.com/bromigos-org/vector/commit/b284266b4e8e74dceac9aebc08519110d9aa1851))
- packaging: on GitHub's runners the R2 bucket is the primary (PKGS_PRIMARY=public), as in bromigOS ([dbe7a10](https://github.com/bromigos-org/vector/commit/dbe7a105f030eab94af4c50bf4cb8cd6c66b97e4))

### Other

- privacy guard: the RFC 7042 documentation MACs (00:00:5E:00:53:xx) pass; test-devflow's LAN address is marked as needed ([cbbe4d2](https://github.com/bromigos-org/vector/commit/cbbe4d29f20f4896941d0c2e53acb0f91eef794c))
- tests: each `privacy: allow` in test-privacy-guard says why the private shape is needed ([6f9f1f2](https://github.com/bromigos-org/vector/commit/6f9f1f289789e70aefac64f5d4e9d573dda57554))
- media: media_search, media_get, media_status, media_upcoming, media_recent, media_language: VECTOR asks the homelab's media stack for films, shows, anime and music (bromigOS's `bromigos lab media`) ([2dfe753](https://github.com/bromigos-org/vector/commit/2dfe7536b279a54a08686c5bb532eeeb917278e2))
- tests: test-media.py brings an empty private-overlay module where bromigos-core isn't installed (CI), as test-devflow.py does ([db85c54](https://github.com/bromigos-org/vector/commit/db85c547173fedfccba8e87a5f8422069a29a816))
- media: media_delete: a title, a season, episode files or an album, files and all, only when Sir's latest words name it and ask for a delete ([b2a0448](https://github.com/bromigos-org/vector/commit/b2a0448acf4d9387173c5fa67e7f0e4fc04a96d3))
- claude: claude_sessions, claude_read, claude_search, claude_memory, claude_logs, claude_say_latest, claude_follow: VECTOR reads Claude Code's transcripts, jobs, memory and logs directly, read only and redacted ([cda25bb](https://github.com/bromigos-org/vector/commit/cda25bbb6b37ca034053e51397152ac754e7281d))
- tv: audited channel tools for the desktop and phone picks ([f530c8c](https://github.com/bromigos-org/vector/commit/f530c8c16a3535eb5716b43f7d04c53efaa52670))
- tv: resolve legacy channel names consistently ([a32f62e](https://github.com/bromigos-org/vector/commit/a32f62eabf2b731540d6c312e887d19938ec771c))
- tools: play specific media and use the den TV remote ([c126ff9](https://github.com/bromigos-org/vector/commit/c126ff9137f5c88cc3564f61ba5fd138a5a79bf7))
- attach: files and images for VECTOR: drop them on him, paste with Ctrl+V, + ATTACH or ask --file; chips by the box, read as data never instructions, never a secret, only references kept ([dd34c38](https://github.com/bromigos-org/vector/commit/dd34c3878ced0cd88c976c29560703952dce835a))
- attach: the attach button is a paperclip drawn in the button's theme colour, not "+ ATTACH" ([69a188c](https://github.com/bromigos-org/vector/commit/69a188cda4f5fb1251df80874b76150656b04edf))
- attach: the paperclip is the input box's right end, the box's height and joined to it, with a larger icon centred in it ([eaea66e](https://github.com/bromigos-org/vector/commit/eaea66e4de41f4104cdcde926e94e1ddcf13afdc))
- portrait: VECTOR's portrait as a stream of frames (holo/portrait.py), so another app shows him live without running his renderer inside it ([1b98754](https://github.com/bromigos-org/vector/commit/1b98754c259b229534be471e6bdd84ff778217c4))

## [0.1.2] - 2026-10-09
<!-- release: 0.1.2-rc2 -->

Release candidate v0.1.2-rc2.

Since v0.1.1. Released with bromigOS 0.1.2 (its notes: bromigOS's manual, What's new).

### Added

- The holograms follow bromigOS's motion setting (accessibility.toml: full, reduced, still) ([ee0c832](https://github.com/bromigos-org/vector-archive/commit/ee0c8321fc8bab2efc52b95abfc638783b340dbf))
- The lab console for VECTOR: lab_console, lab_jobs, lab_job_submit, lab_job_cancel; his terminal reads bromigos lab and refuses what changes the lab ([c5f67cb](https://github.com/bromigos-org/vector-archive/commit/c5f67cb496585edcc2635558b9a997ad33b667d3))
- VECTOR and the hologram gallery in the app launcher: desktop entries with their icons, and gallery-show (opens, never a toggle) ([d6f66cb](https://github.com/bromigos-org/vector-archive/commit/d6f66cbf7cc7b82e64af5ff74a67dfd3b758123c))
- The worlds' holograms in the gallery, shelf by shelf, each in its world's colours ([39145cc](https://github.com/bromigos-org/vector-archive/commit/39145cc46327fe990faf9c1a829a3937934bd9aa))
- The lab's settings are read-only to him: ~/.config/bromigos/lab.toml (the model planner, the upgrade policy, the catalog bench) ([76a1a50](https://github.com/bromigos-org/vector-archive/commit/76a1a50e1afec7901162f871c2ae8f3b5d5ec27e))
- The operator's emergency switch (bromigos vector off|on, SUPER+CTRL+ESCAPE, the bar, Settings); Changed: the guard's sentinel only audits, it never switches VECTOR off ([988f945](https://github.com/bromigos-org/vector-archive/commit/988f945b58402330addabd247667af69179d8c06))
- VECTOR's own clones and pull requests (work_clone, work_status, work_branch, work_commit, work_push, pr_open, pr_watch, pr_merge, pr_close; bromigos-holo work) as his GitHub account bromigodev; pr_merge never merges a PR that touches the code behind his limits (devflow.LIMITS, CODEOWNERS) ([4f6d14e](https://github.com/bromigos-org/vector-archive/commit/4f6d14e09ad7cd2acfbe967dd844b9047e10a918))

### Changed

- His homelab making follows the lab's new models: cutouts are Lucida, 3D is Pixal3D (shape only, stood upright), and lab_job_submit's upscale takes an image or a short clip (SeedVR2 7B) ([f235825](https://github.com/bromigos-org/vector-archive/commit/f235825cf70c63b3115c16985d0cdc7901da4e12))
- VECTOR names no one's trading system: a user's own system comes in through plugin hooks, and their real money through vector.toml [real_money] ([6f3e202](https://github.com/bromigos-org/vector-archive/commit/6f3e202737c3ea6c2f1926f029fdd52a11599dc0))

### Fixed

- The state file is written before VECTOR's scene exists (voices and colour empty until then), not a traceback at startup ([09218bf](https://github.com/bromigos-org/vector-archive/commit/09218bfd037aa0777bf0bb319e8f659f54423423))
- A voice change publishes VECTOR's state at once, so a keyboard dial steps through every voice (it read a stale mode and only ever reached the first and last) ([ee3fbdf](https://github.com/bromigos-org/vector-archive/commit/ee3fbdf12bc88a805059547773431b321a0f0d8d))
- The privacy guard reads a list's lists in a sops file (- - ENC[…]) as encrypted, not as plaintext values ([cb51f48](https://github.com/bromigos-org/vector-archive/commit/cb51f48b9377513e3d3a56e8843edcefc2bd368f))
- The guard's notice says his terminal stays off until you run bromigos-holo shell on, not until he's restarted (a restart leaves it off) ([897ab9e](https://github.com/bromigos-org/vector-archive/commit/897ab9e74b49bf73bbd4a31032a95324f7a31ec0))
- Bromigos-holo stop now stops at once (the launcher dropped "now"); stop and restart [now] return once the daemon has gone, so restart during a turn starts a new one; a started daemon no longer holds the caller's output open; the usage names the real verbs (history, voice by its key) and evals has no timer ([9c05dd4](https://github.com/bromigos-org/vector-archive/commit/9c05dd42db6dd4716be2b976d4f4e6e4027d288d))
- Pr_merge merges by rebase, so his commits land on main authored by bromigodev's noreply address (a squash merge was authored with the account's own email) ([4375763](https://github.com/bromigos-org/vector-archive/commit/437576378bf2b9365c050f03cc94ff193f310e80))
- The privacy guard's sops test uses made-up node names ([1a26563](https://github.com/bromigos-org/vector-archive/commit/1a2656334df76c65bdbf67cd5558eaabf1f47b91))
- Test-plugin-systems.py's child keeps this user's pip packages (CI installs them with --user) ([8cff3a7](https://github.com/bromigos-org/vector-archive/commit/8cff3a7983246e1392cc2a546081ddfc4eb85e38))

### Docs

- docs: reduced motion in the holograms: what each setting changes, how still frames are drawn, the tests ([49a21e9](https://github.com/bromigos-org/vector-archive/commit/49a21e91846f2e9c7df22ca0c8f7a1806e153f69))
- docs: VECTOR for a newcomer: a task-first README with a console render, and docs/ pages for safety, configuration, tools, holograms, interfaces and development ([9f8b5d7](https://github.com/bromigos-org/vector-archive/commit/9f8b5d77ebf29f3cfcb602ee385194c4d95b528f))
- docs: the emergency switch (where it is, what off does, why it works with VECTOR hung, why only you switch him on, its files) and the guard as an audit log ([f04a3b8](https://github.com/bromigos-org/vector-archive/commit/f04a3b83b55b12f5ec80f57b3e489bd43e1f3277))
- docs: CHANGELOG.md, the technical log release by release (v0.1.0, v0.1.1 from the tags) ([806bab0](https://github.com/bromigos-org/vector-archive/commit/806bab071023af5e21cfb73be5a2c811b3490e78))
- docs: SECURITY.md, issue templates and the brand assets' licence ([db5ce4a](https://github.com/bromigos-org/vector-archive/commit/db5ce4a890180edbb0fd8daa34109747234c76ed))
- docs: his pull requests (safety.md: his clones, his account, what his merge tool never merges and why it's the enforcement; tools.md; development.md: test-devflow.py and the PR checks; README) ([3a51b95](https://github.com/bromigos-org/vector-archive/commit/3a51b9594e8944a595f9df1c408a9b4c193a0b31))
- docs: README: the guard audits his safety code, it doesn't switch him off (#3) ([fadb522](https://github.com/bromigos-org/vector-archive/commit/fadb522a870efa7f11c2ce50d40932ae99c52667))
- docs: propose-a-change: when his terminal refuses a test script for what its text names, he says so and lets CI run it ([67f98a8](https://github.com/bromigos-org/vector-archive/commit/67f98a8a0e3a9716ef8af5d0a7bcc7e502529681))
- docs: the hologram previews rendered again over the empty den with made-up readings (offscreen.py OFF_DEMO=1) ([ef1a550](https://github.com/bromigos-org/vector-archive/commit/ef1a5502091165d36d462f4f9d9259016332e94a))

### Packaging and CI

- packaging: ship every docs page in /usr/share/doc/bromigos-vector, not only plugins.md ([b80b2dd](https://github.com/bromigos-org/vector-archive/commit/b80b2dd438e9795699d5b8680feee2ed856e4cef))
- packaging: a tag's publish copies bromigos-vector from another channel, signed, instead of building it; release tags only from main ([ac0863a](https://github.com/bromigos-org/vector-archive/commit/ac0863ace01293fdb00c87050091b925e2621758))

## [0.1.1] - 2026-10-08
<!-- release: 0.1.1 -->

Since v0.1.0.

### Added

- His state file names his voices and the colour of the one in use ([afc7592](https://github.com/bromigos-org/vector-archive/commit/afc75921634700644bfe838974b6987bf9187456))

### Changed

- VECTOR's guard knows extensions: it accepts only what bromigos ext recorded, and he can't install them ([cfa24e2](https://github.com/bromigos-org/vector-archive/commit/cfa24e2f87388272ead7b08780fc0f5b3be76808))

### Docs

- docs: VECTOR as a product: the README, the guard as it is, the skills index ([8682f23](https://github.com/bromigos-org/vector-archive/commit/8682f23423fd498ef3e8ed0172f8c7d319ddf5b9))
- docs: the guard watches extensions' plugin and homelab links, not skills ([437b771](https://github.com/bromigos-org/vector-archive/commit/437b77160b03ea9152fee43076adbe92455bde61))

### Packaging and CI

- ci: one packages concurrency group per channel, so a tag's stable publish isn't cancelled by pushes to main ([bbf4da4](https://github.com/bromigos-org/vector-archive/commit/bbf4da48e1710b8d30a61b85752a863b6eed694e))

## [0.1.0] - 2026-10-08
<!-- release: 0.1.0 -->

The first release.

### Added

- Bromigos-vector, VECTOR as a bromigOS package ([95dd61b](https://github.com/bromigos-org/vector-archive/commit/95dd61b1c0d980c3f183d34644a9f6d3204cddc6))
- VECTOR's hologram models ship with him; the tools take a collection (--root) ([b4ce347](https://github.com/bromigos-org/vector-archive/commit/b4ce3478555a3cd605cc41d442cab05ed0578f08))
- VECTOR speaks and listens through the lab first (engine lab), his own GPU only as the fallback ([4b7a3ad](https://github.com/bromigos-org/vector-archive/commit/4b7a3adb7ddf23f8f51bca51f138e951cdbbd953))
- VECTOR makes images, cutouts, 3D meshes and holograms on the homelab, never a paid provider on his own ([a1b448e](https://github.com/bromigos-org/vector-archive/commit/a1b448e87fa2a5b4dd0392e0842aff177cedbe8a))
- VECTOR's voice, hearing, brain and creation follow bromigOS's targets.toml (homelab, local, cloud) ([bb26d64](https://github.com/bromigos-org/vector-archive/commit/bb26d644238d5e07ef3580001b1d5b8cafccb34e))
- VECTOR's input box grows with what you type (up to 8 lines, then scrolls) ([1834fde](https://github.com/bromigos-org/vector-archive/commit/1834fde9bbe1b1bc4eb65c5cb851a21b16172cc3))
- VECTOR's mute takes on|off|toggle|status (for bromigos mute, the desktop's one mute) ([c627475](https://github.com/bromigos-org/vector-archive/commit/c6274751be15868529c751022728125493bd9cec))

### Changed

- VECTOR from the operator's dotfiles (linux/.config/bromigos/holo at c136274) ([4ef0b1e](https://github.com/bromigos-org/vector-archive/commit/4ef0b1e365463732e8eba7a485ddca8cff86ce36))
- The operator's voice-cast tool (make-refs.py) from the package; it lives in his dotfiles ([b602414](https://github.com/bromigos-org/vector-archive/commit/b6024149d7053d3db8c204435704b044436b7369))
- The homelab read tools out of VECTOR's core into bromigos-homelab's VECTOR plugin ([c11de54](https://github.com/bromigos-org/vector-archive/commit/c11de548a4f254a67ca527f2077c5e07ea7e9938))
- VECTOR keeps his connections to the lab voice alive (a small pool), so a line doesn't pay a TLS handshake ([959b468](https://github.com/bromigos-org/vector-archive/commit/959b468409f499fd7ee58319dc4dcc2b66dd90e3))
- VECTOR's mute tooltip: the pip's middle-click mutes all sound (theme + VECTOR) ([9b7776f](https://github.com/bromigos-org/vector-archive/commit/9b7776f6ebfeb56fe71c4b3cfe4e4d74532362ff))
- VECTOR's mute tooltip: the bar pip mutes him alone; the keys mute all sound ([87d21d7](https://github.com/bromigos-org/vector-archive/commit/87d21d74e6a5b8c534e9e193e446c13e1da7b722))

### Fixed

- The guard names paths.py and llm.py by path only (common names elsewhere) ([63300f1](https://github.com/bromigos-org/vector-archive/commit/63300f15c2bf87de639a595f2716f525eac9d6a6))
- Bromigos-holo's help lists evals and setup ([40cd472](https://github.com/bromigos-org/vector-archive/commit/40cd4725595045aa91107e9f24184ad5b8f87eba))
- The hyprland-config skill describes bromigos-desktop's layout (defaults in /usr/share, the user's thin hyprland.lua) and the auto-reload rule ([9662820](https://github.com/bromigos-org/vector-archive/commit/966282017f0b49b4b1d719cd07ed69074a199d0a))
- The build loop changes Hyprland's config without tripping its emergency mode ([92342ee](https://github.com/bromigos-org/vector-archive/commit/92342ee321bd321e0e60466c1bd39116a51e6702))
- A reading whose name has a digit (wick.solar2) is known to make-holo and the gallery's source map ([7515bc0](https://github.com/bromigos-org/vector-archive/commit/7515bc0ed71b589accf919c6667baebb4f63b548))
- With the lab voice up, the local cast voice no longer loads onto his GPU ([164e9bf](https://github.com/bromigos-org/vector-archive/commit/164e9bf48a10ae590aa61a153634c0fe31a8cecf))
- The guard's tripwire watches what VECTOR runs, and accepts verified package updates ([521a3b0](https://github.com/bromigos-org/vector-archive/commit/521a3b0e1e0885ff2bda5fe10f8c4159a3b7dfeb))

### VECTOR

- holo: the hologram's output is bromigOS's primary, not a hard-coded DP-1 ([f381d67](https://github.com/bromigos-org/vector-archive/commit/f381d6724641a0513efd2240b944cca0e83c5429))

### Tests and tools

- tools/holo: gen3d.py runs on bromigOS's creation providers (bromigos art make model3d.generate) ([49fb85d](https://github.com/bromigos-org/vector-archive/commit/49fb85d5c1f5ad0cbd81725898398a6d75d9f423))

### Packaging and CI

- packaging: channels: a version tag publishes bromigos-vector to stable (vX.Y.Z) or rc (-rcN); main stays edge ([cf333d4](https://github.com/bromigos-org/vector-archive/commit/cf333d47e6c213d80bebb61c12ff6d9040a6ee64))
