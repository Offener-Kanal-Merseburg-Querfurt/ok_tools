# OK-Tools Architecture Overview

## Table of Contents

1. [Project Overview](#project-overview)
2. [System Architecture (C4 Model)](#system-architecture-c4-model)
3. [Django Application Structure](#django-application-structure)
4. [Architectural Patterns](#architectural-patterns)
5. [Technology Stack](#technology-stack)
6. [Development Setup Guide](#development-setup-guide)

---

## Project Overview

### Purpose

**OK-Tools** is a comprehensive Django-based management system for the "Offener Kanal Merseburg-Querfurt e.V." (OK MRSQ), a community media organization. The system manages multiple interconnected domains:

- **Equipment Rental Management**: Track and manage equipment rentals with availability checking and reservation system
- **Inventory Management**: Maintain detailed inventory records with hierarchical location tracking, inspections, and audit logs
- **License Management**: Handle media licenses and permissions
- **User Registration & Profiles**: Manage user accounts with membership status and permissions
- **Project Planning**: Track media projects and productions
- **Contribution Tracking**: Record and manage user contributions
- **Media File Management**: Organize and manage video/audio files with archive and playout integration, automatic copying during planning, and archive protection
- **Dashboard & Analytics**: Provide real-time insights into system operations

### Key Characteristics

- **Multi-tenant Ready**: Supports multiple organizations with different access levels
- **Event-Driven**: Uses asynchronous events for inter-module communication
- **Service-Oriented**: Implements service layer pattern for business logic separation
- **API-First**: RESTful API for all major operations
- **Scalable**: Uses Celery for asynchronous task processing
- **Monitored**: Integrated Prometheus metrics and JSON logging

### Recent Updates
- **Send or export a period (4.99.0)**: `planung/services/period_service.py` – `parse_period` (max `MAX_PERIOD_DAYS` = 62), `check_period`/`check_day` (dry run with `build_playout_schedule`: status `ok`/`skipped`/`overlap`, blocks with item counts, local issues, `duration_changed` from `enrich_plan_items`), `send_day`/`send_period` (call `playout_import_service.send_playout_import` and `send_playout_schedule`, the day plan's services; days without plan or items are skipped so their Ondea blocks are not deleted; exceptions are caught per day) and `export_period` (days in `day_export` format, also used by `export_day_plan`). `import_result_dict`/`schedule_result_dict` are shared with the day views. Endpoints (staff only, like the day buttons): `GET /api/planning/period/check/`, `POST /api/planning/period/send-day/` (one day), `GET /api/planning/period/export/` (attachment). `static/planung/js/period_send.js` drives the dialog in `calendar_weeks.html` and sends day by day: each request is as short as a day button (no nginx timeout for 62 days × Ondea), progress and results per day, no Celery state to poll.
- **Weekday and colour of the playout blocks (4.98.0)**: `broadcast_blocks.day_name` builds the block name `<name> <Mo..So> DD.MM.YYYY` from its own `WEEKDAYS_DE` tuple (not `strftime('%a')`, which depends on the locale); `external_id` is unchanged. `PlanungConfig` gained `block_color_mo` … `block_color_so` (migration 0015, `#RRGGBB` via `BLOCK_COLOR_VALIDATOR`, preset palette), listed in `BLOCK_COLOR_FIELDS` in `date.weekday()` order; `PlanungConfig.block_color(plan_date)` returns the lower-case colour. `build_playout_schedule` takes it once per day (optional `color` argument) and `_block_payload` puts it as `color` on every block, the default "Sendeblock" included; Ondea validates `^#[0-9a-fA-F]{6}$` and draws the block as background with alpha plus a left stripe. Colour follows the weekday (asked for: "Monday blue, Tuesday red"), not the block definition, so `BroadcastBlock` has no colour. `PlanungConfigAdmin.formfield_for_dbfield` edits the fields with `<input type="color">` (always holds a value, so the fields are required); the calendar admin passes `weekday_headers` (name, colour) for a coloured line under each weekday header.
- **Broadcast blocks, sent to the playout as blocks (4.97.0)**: new model `planung.BroadcastBlock` (migration 0014; `config` FK to the `PlanungConfig` singleton, `name`, `start`, `end`, `key` slug set once from the name in `save()` and never changed, because it is part of the block id in Ondea), edited as an inline on the planning configuration; `BroadcastBlockFormSet` refuses blocks that overlap on the 24-hour clock. `planung/services/broadcast_blocks.py` turns them into `Block`s (seconds after midnight, an end at or before the start is the next day) and falls back to one block `sendeblock`/"Sendeblock" from `registration.organization_config.get_broadcast_start/end` while none exist, so existing installations keep their window. The calendar admin (`broadcast_blocks` in the context, `json_script` `planningBroadcastBlocks` for `calendar_weeks.js`) and `views.compute_week_stats` count all blocks; the JS checks "outside block", free time, large gaps and placing per block (`blockIndexOf`, `secondsInBlocks`, `nextInBlock`). `playout_import_service.build_playout_schedule` sends `{date, status, blocks, items?}`: one block per definition with `external_id` `oktools-plan-<ISO date>-<key>` (stable, so Ondea replaces the block on every push), name `<name> DD.MM.YYYY` (Ondea treats blocks with the same name as reruns) and exactly its window (`planned_duration_sec` for a whole-day block), even with `items: []`, which deletes it in Ondea. A row goes to the block its start lies in (plan order, a clock jump back of more than 12 h is after midnight), may run past its end, and rows outside every block go into the flat `items` list as before; a row without start follows the previous row in its block, outside it becomes a local `missing_start` issue. Ondea's rerun distribution measures a block by its window, so the window is the configured one and is never widened. `send_playout_schedule` read `unmatched`/`rejected` as lists while Ondea answers `rejected` as a number and lists the rows in `issues`, so rejected rows were never shown; `_parse_issues` now reads `issues` (old lists still accepted) and adds title, number and start of the sent row, `PlayoutScheduleResult` carries `rejected` (count), `issues` and `blocks` with German `reason_label`/`action_label` (also `rejected`: Ondea takes a block whole or not at all and keeps the old one, shown in red), and the day plan modal shows them in `#playoutScheduleResult`. The pull API uses `build_playout_schedule_items` and keeps its flat rows. Contract: Ondea `docs/API-OKTOOLS-SCHEDULE.md`.
- **Media library links for new releases (4.96.0)**: task `licenses.tasks.link_new_releases_to_mediathek` (nightly 03:00) collects releases of the last `days_back` (60) days without `mediathek_url`, reads the organization's channel once with `peertube_service.channel_videos_by_number` (newest first, stops before the period, one `/videos/{uuid}` call per video for `pluginData.videoNumber`) and sets the `/w/<shortUUID>` link where exactly one video carries the number; queryset update, no mail. The existing rescans only take numbers from `TagesPlan` and `Contribution`, so OK Magdeburg (neither kept in OK-Tools) had 3 links for 160 videos.
- **Year in review without broadcasts (4.96.0)**: `RueckblickConfig.count_broadcasts` (migration 0004, default on). Off, `selectors.year_stats`/`channel_stats`/`recipients` take `broadcasts=False`: `_release_stats` counts `_new_films` (not screen boards, `created_at` in the year, confirmed or with a `VideoFile` via `_with_video`) as premieres with titles, runtime, `premiere_months` and pictures of the longest films; `_mediathek_stats` reads the new films; `recipients` are active users with a new film or a `RentalRequest` (issued or later) touching the year (`_renters`); `has_cards` decides in `services/build.build`. In both modes `recipients` keeps only profiles of `notifications.org.own_media_authority()` when one is set. `cards.build_cards` then makes the month card from new films; the channel skips airtime, live, people on air and the separate releases card. The admin list shows "New films" instead of "Broadcasts". Asked for by OK Magdeburg (oktools-md), which records only a few broadcasts in OK-Tools: with broadcasts 7 people would get cards, by releases (confirmed or with video) and rentals about 90 of their own users.
- **Developer credit (4.95.0)**: `ok_tools/templates/ok_tools/_developer_credit.html` ("Entwickelt von denken360", https://denken360.de) is included under the version in the Unfold sidebar (`unfold/helpers/navigation.html`), in the `footer` block of the classic `admin/base_site.html` and below the content of the user `base.html`, so admins and users can find the developer.
- **Item history in the rental area (4.95.0)**: `rental.views.ItemHistoryView` (`/rental/admin/item-history/`, sidebar "Item history") reads through the new `rental/selectors.py`: `find_items_for_history` (exact inventory or serial number first, otherwise `icontains` on number, owner number and serial, max 50) and `item_rental_history` (all `RentalItem`s of the item with their `RentalTransaction`s and `RentalIssue`s prefetched). Asked for because staff could only trace who had a device through the separate admin lists of rental items and transactions. `RentalListView` search also matches `items__inventory_item__inventory_number` via a subquery, so each rental appears once. Rentals still reference the `InventoryItem`, not the `InventoryUnit`, so the history is per item.
- **Reel caption in the morning mail (4.94.0)**: while Instagram posting is off, `build_daily_reel_reminder_context` adds `manual_post` per reel from `reel_posts.manual_post_info`: the caption template filled at once (no late placeholders, the mail goes out on the broadcast day; `{hook}` drops out because the hook is not stored) and `collaborators_for`. The mail templates show it as a block to copy next to the download link. Made because Meta restricted the channel's business portfolio and the OK-Tools app for "automation" (Dec 2026): reels are now posted by hand, e.g. with the Business Suite planner.
- **Year in review for one person, editable mail (4.94.0)**: `RueckblickAdmin.build_one_view` (`build-one/`, button "Karten für eine Person") lists `selectors.recipients(year)` and runs `services/build.build` for the chosen user in the request, optionally `services/mail.send`; staff no longer need "Make all cards" for a broadcast added late. `RueckblickConfig.mail_subject`/`mail_body` replace `mail_text` (migration 0003 moves a stored `mail_text` into the body): `services/mail.compose` fills `{name}`, `{year}`, `{organization}` and the four links into them, empty fields fall back to `standard_subject`/`standard_body`, which render the translated `email/rueckblick_*` templates with the placeholders; the settings form shows the standard text while none is stored and refuses a text without a link.
- **Cover typography per graphic (4.93.0)**: `CoverOverlay` gained `title_font`/`body_font` (uploads to `cover_fonts/`), `subtitle_color`, `uppercase`, `text_outline`, `title_max_size` (migration 0033). `OverlayCover._font_config` swaps the font paths of the `CoverConfig` for the graphic's own, `text_area.subtitle` gives the author line its own box (`_draw_subtitle`), `valign` places the title block, and `renderer.words_fit` makes both renderers shrink the title before a word is split (`_wrap_text` breaks after hyphens first). Made for overlays built from Canva templates, whose look lives in their fonts and text surfaces.
- **Channel's year in review (4.92.0)**: `rueckblick.KanalRueckblick` (one per year, token, numbers, cards, `public`) is built by `services/build.build_channel` (task `build_channel_task`, admin button) from `selectors.channel_stats`: the per-user helpers `_broadcast_stats`, `_waiting` and `_rental_stats` accept `user=None` for the whole channel (exchange imports and info blocks are no new films there), plus profiles (verified, members), releases, `austausch` imports/exports, `projects` participants and age groups, reel files in `media_files` (`REEL_MARK`), new inventory items and `media.channel_library` (export of the year or `MediathekDay`). `cards.build_channel_cards` makes the cards, the month card counts new films. The token pages open for staff only until `public`, then also `kanal/<year>/` (`views.channel`); downloads are named `kanal-jahresrueckblick-<year>-…`.

- **Media library statistics (4.91.0)**: PeerTube shows viewers and watch time only to the channel owner, so `LicensesConfig` gets a login (`peertube_username`; the admin password field is used once for the OAuth password grant, only the tokens are stored). `licenses/services/mediathek_stats.py` renews the tokens on every run and, on a refused refresh token, drops them and emits `licenses.mediathek_login_lost`. The nightly `collect_mediathek_stats` reads `/stats/timeseries/viewers` and `aggregateWatchTime` per day (28-day steps, only videos whose view counter changed, last two days again) into `MediathekDay`, and `/stats/retention` (all time) as the share at 90 % into `MediathekVideo`. Staff get *Mediathek-Statistik* (period kept in the session, totals, CSV), authors a dashboard tile and a box on the release page; the year in review falls back to these numbers when no export of the year is loaded. Watch links are turned into UUIDs in `peertube_service.video_uuid` (`/w/<id>` is base 58).
- **Year in review: new films, airtime, film frames, media library views (4.90.0)**: `rueckblick` cards now lead with the new films (titles, runtime) and airtime; repeats have no card, the programme of the year and the month bars are measured in airtime. `services/media.py` takes a frame from the release's `VideoFile` with ffmpeg (four moments, the sharpest; the bottom fifth with subtitles cut off) or the PeerTube preview, and gives the media library numbers of `License.mediathek_url`: from a yearly PeerTube database export (`deployment/scripts/peertube-year-stats.sql`, loaded with `manage.py rueckblick_mediathek` into `media/.rueckblick/<year>/mediathek.json`) views, time watched and views to the end of the year, else the public `views` so far. `Card.pictures` puts two film pictures with their titles on the new-films card (else the airtime card) in `render.py` (4.90.1; before, one frame faded into the cover and the new-films card). Routes `<token>/story/` (full screen on the phone) and `<token>/wide/`, used with the ZIP link in the mail.
- **Year in review (4.89.0)**: New optional app `rueckblick` (`RUECKBLICK_ENABLED`, needs licenses/contributions). `selectors.year_stats(user, year)` counts from `Contribution.broadcast_date` (past only, screen boards excluded): a film premieres in the year when its earliest contribution is in it, because imported releases carry the import date in `created_at`; rentals from `RentalRequest`/`RentalItem`/`RoomRental` clipped to the year. `cards.build_cards` turns the numbers into `Card`s (zero cards skipped), `services/render.py` draws them with Pillow (variable Archivo, `story` 1080x1920 and `wide` 1920x1080), `services/build.py` stores one `Rueckblick` per user and year (random `token`, numbers, card list, rendered/mailed/opened times) with the PNGs in `media/.rueckblick/`, served only by `views.picture`/`archive`; nginx refuses `/media/.` dot folders. `services/mail.py` sends the link (`email/rueckblick_*`), `tasks.build_all_task`/`send_all_task` run from the admin buttons. `RueckblickConfig` (year, dashboard banner window, website, mail text) feeds `views.banner_review` for the user dashboard.
- **Signed releases and the update agent (4.88.0)**: a release is a signed tag (`vX.Y.Z`, `stable-vX.Y.Z`, SSH signatures checked against `deployment/release-keys/allowed_signers`). `deployment/scripts/release.py` checks version, the two operator lines of the `CHANGES.md` section (`Unterbrechung:`, `Datenbank:`) and that `Datenbank: Migration` matches the migrations added since the previous tag, then tags. `deployment/update/oktools-update.py` runs on the host as the deploy user (no root; copy in `ok_tools_production/update/bin/`, crontab), installs a tag after pre-checks and a `pg_dump`/image backup via `update.sh` with `OKTOOLS_UPDATE_NO_GIT=1`, verifies login page, migrations, Celery ping and container health, and rolls back code, image and (when migrations were added) the database. State in `update/status.json`. Timers: systemd units with `User=` the deploy user when root or passwordless sudo is there, otherwise the user's crontab. The `updates` app is the web side: `UpdateHostReport` (pk=1, the agent's status) and `UpdateRequest` (action, tag, planned time, state, who); `updates/api.py` is `/internal/update/host-sync/` (guards shared with the storage endpoint in `ok_tools/internal_api.py`), `updates/views.py` the superuser page *System -> Update*, events `system.update_available` / `update_done` / `update_failed`.
- **Network shares mounted by the server (4.88.0)**: `StorageLocation` gained the connection fields (`mount_kind`, `mount_location`, `mount_remote`, `mount_slug`, `mount_username`/`mount_domain`, `mount_password` Fernet-encrypted, `smb_version`, `mount_read_only`, `mount_config_version`) and the agent's answer (`mount_status`, `mount_error`, `mount_free_bytes`/`mount_total_bytes`, `mount_checked_at`, `mount_state`); `StorageAgentReport` (pk=1) holds the host report. `media_files/storage_mounts.py` parses addresses (`parse_location`), validates and derives the path (`clean_mount`), encrypts, builds the agent list (`agent_storages`) and stores reports (`apply_report`); `storage_agent_api.host_sync` is the token-guarded, host-only endpoint `/internal/storage/host-sync/`; `storage_mount_notify` emits `media_files.storage_down` (action item for the subscribers) and `storage_back` (closes the open items; in-app notifications only, no e-mail). Mounting happens outside the containers (they run without root) by `deployment/storage/oktools-storage.py`, a root-owned copy installed by `install-storage-agent.sh` with a systemd timer; the shares reach web and the workers through one `rslave` bind of `/srv/oktools/volumes` in the generated override. Storages without `mount_kind` keep the hand-mounted path.
- **Signing link recipient (4.87.0)**: `SigningSession.emailed_to`/`emailed_at` are set by `signing.send_link_email()` after the mail went out and shown with the open links on the license change page, so staff see who got a link and when without the logs.
- **Signing links for later (4.86.0)**: `licenses/services/signing.py` holds the QR session logic: `default_session_lifetime()` from the new `LicensesConfig.sign_session_minutes` (default 10, used by both site endpoints instead of a hard-coded 10 minutes), `create_long_link()` for one unconfirmed license (`LONG_LINK_DAYS` = 1, 3, 7), `open_links()`, `revoke()` (status `cancelled`) and `send_link_email()` (`email/license_sign_link_*`). Admin endpoints `<id>/sign-link/` and `<id>/sign-link/<token>/revoke/` (change permission) back the "Link für später" block of the license change page; long sessions are bound to the license, so `SubmitSigningSessionView` stores the signature on it without an open page, and refuses once the license is confirmed. Only these sessions live longer, so a leaked QR code still expires within minutes. `cleanup_signing_sessions` keeps pending sessions that have not expired.
- **Posts on Mastodon (4.85.0)**: `PLATFORM_MASTODON` is a fourth platform. `beitraege/services/mastodon.py` (REST API with a bearer token: `check`, `limits` from `/api/v2/instance`, `upload_media` waiting for HTTP 202 processing, `post_status` with an `Idempotency-Key`, `delete_status`). `BeitragsConfig.mastodon_*` (server, token as secret field, visibility, `mastodon_max_characters`/`mastodon_max_photos` filled by the connection test), `Thema.signatur_mastodon`/`mastodon`; `workflow.problems` checks `mastodon.length` (links as 23 characters); `_publish_mastodon`, `_withdraw_mastodon`. Migration `0007_mastodon`.
- **Posts: link in the website text, tidy platform texts (4.85.0)**: `workflow.compose` puts `beitrag.link` into the website text too, and `wordpress.paragraphs` makes addresses clickable; `_publish_website` appends the link only when an older text lacks it. `workflow.tidy`, called by `mark_edited` (admin formset and phone edit page), puts an empty line before and after a link-only line and before a hashtag line, because hand edits left them glued to the text on Facebook and Instagram.
- **Posts: correct, hold back, withdraw (4.84.0)**: The edit view is `_edit_page(request, beitrag, user, token=None)`, reached by `bearbeiten` (login) and `freigabe_bearbeiten` (signed mail token, approvers only, since the token already allows approving); `aktion=freigeben` saves and calls `workflow.approve`, and `notify.tell_author_changed` tells the author (event `beitraege.changed`, mail `beitrag_geaendert`). `workflow.unapprove` moves `approved` back to `submitted` with a conditional update, so a running publish wins. `workflow.withdraw` calls `wordpress.trash_post` (DELETE without `force`), `facebook.delete_post` (page token) and `instagram.delete_media` (needs `instagram_manage_contents`) per published platform; success sets `BeitragZiel.STATUS_WITHDRAWN`, failures keep `published` with the error. The post becomes `withdrawn` when nothing is published any more; `workflow.DONE` keeps withdrawn platforms out of `publish`, `problems` and text rebuilding. Views `zurueckziehen`/`freigabe_zurueckziehen` ask first; admin actions `unapprove_action`, `withdraw_action`; event `beitraege.withdrawn`; migration `0005_withdrawn`. `meine` adds the posts approved by the user (`approved_by`), so the approver reaches the withdraw page on the phone. `BeitragsConfig.wordpress_comments` (default off, migration `0006`) sets `comment_status`/`ping_status` in `wordpress.create_post`.
- **Posts: authors, staff-only approvers, new name (4.83.0)**: `BeitragsConfigForm` adds a non-model field `autoren` (FilteredSelectMultiple) that sets the members of the group `Posts schreiben` (`writers_group()`, created with `add_beitrag`). The topic approvers and the authors are chosen from `staff_choices()` (active staff plus those chosen earlier) and labelled by `approver_label()` ("First Last (mail)"). The German texts call the module "Posts" instead of "Beiträge" (the videos keep that name); migration `0004_rename_periodic_tasks` renames the two periodic tasks.
- **Drafts and deleting posts on the phone (4.82.0)**: `neu` and `bearbeiten` take `aktion=entwurf`: `BeitragForm(draft=True)` makes the text optional and skips the consent/platform checks, the post stays `draft` (or `rejected`) and nobody is notified; `meine` links drafts to `bearbeiten`. New view `loeschen` (GET asks, POST deletes) guarded by `Beitrag.may_delete` (author, status in `EDITABLE`). A `post_delete` receiver on `BeitragFoto` removes the upload and its cached renditions after the commit. The publishing time is wrapped in `_zeitpunkt.html` (switch plus date field) because iOS shows today's date in an empty `datetime-local`. The mobile pages got tabs instead of the top links, status labels in the list and Django messages (`.flash`).
- **Posts for Instagram, Facebook and the website (4.81.0)**: New app `beitraege`. `Beitrag` (title, text, link, topic, consent, `publish_at`, status) has `BeitragFoto` (upload, order, `fokus_y`, random `token`) and one `BeitragZiel` per platform with its own text, status, remote ID, permalink and error. `Thema` holds hashtags, signatures per platform, WordPress categories/tags, default platforms and approvers (M2M); the permission `beitraege.freigeben_alle` covers every topic. `workflow.py` builds texts (`compose`, kept when edited), checks (`problems`), submits, approves (one approval), rejects and publishes per platform; failures stay with their platform (`partial`/`failed`, `retry`). `services/images.py` opens HEIC (pillow-heif), applies the EXIF rotation, drops metadata and crops 4:5 for Instagram; renditions are served publicly under the photo token for Meta. Instagram carousels and Facebook multi-photo posts are new functions in `tools/services/instagram.py` and `facebook.py` (same token as the reels); `services/wordpress.py` uploads media and creates the post with a gallery block. Mobile pages: `neu`, `eingereicht`, `pruefen` and the signed mail link `freigabe/<token>` (`notify.py`). Events `beitraege.submitted`, `.rejected`, `.failed`; periodic task `publish_due_beitraege`. Nothing lives below `/admin` (often closed to the internet): `bearbeiten` lets authors fix returned posts and approvers edit platform texts and crops on the phone. Uploads are re-encoded without EXIF/GPS on save and stored in `media/.beitraege/` (not served by nginx); `links.py` signs preview URLs, and renditions are public by token only from the approval on (`Beitrag.PHOTOS_PUBLIC`). `mailin.py` reads a posts mailbox over IMAP every 5 minutes (`fetch_mail_beitraege`): code in the subject, sender must be active staff with `add_beitrag`, auto replies ignored, `Beitrag.mail_message_id` prevents double imports; posts with photos but without the consent line stay drafts. `pwa.py` serves the manifest, the service worker (`templates/beitraege/sw.js`, scope `/beitraege/`, caches only the offline page and icon), the app icon (small logo or initials, rendered with Pillow) and the Android share target `teilen/`: the service worker keeps shared files in the cache `beitraege-geteilt` and `neu.html` puts them into the file field.
- **Reels on the Facebook page (4.80.0)**: The Instagram content publishing API has no way to share a reel to Facebook, so `tools/services/facebook.py` publishes it a second time through the page's Reels Publishing API: `video_reels` start, upload from the public reel URL via `rupload.facebook.com` (`file_url` header), finish with `video_state=PUBLISHED`, then `status`/`permalink_url` polling. The page token comes from the stored system user token (`GET /<page>?fields=access_token`). `reel_posts.check_and_publish` marks a post `facebook_status=pending` after Instagram (`queue_facebook`), `tools.tasks.check_reel_post` starts `publish_reel_to_facebook`, `check_facebook_reel` polls every minute for 15 minutes. `ToolsConfig.facebook_enabled`/`facebook_page_id` and `is_facebook_configured()` (Facebook Login only); `ReelPost.facebook_*` fields (migration `tools.0021`); failures raise `tools.facebook_post_failed` and leave Instagram untouched; `facebook_problem` checks 3-90 s (ffprobe) and 30 reels per 24 h before approval and publishing.
- **Instagram caption from the reel, fixed hashtags, author collab (4.79.0)**: `okmq_render_reel_task` passes the hook from its payload through `tasks._create_reel_post_draft` to `reel_posts.create_draft(..., hook=)`, filling the new `{hook}` placeholder (the default template starts with it; migration `tools.0020` updates templates still at the old default). `fit_caption` shortens `{beschreibung}` with `reel_posts.shorten` (last sentence end, else word + "…") so a draft stays `LATE_RESERVE` (200) characters under Instagram's 2200; `render_caption` uses the same cut instead of slicing. `ToolsConfig.instagram_fixed_hashtags` is merged with the license tags by `hashtags_for`. `LATE_PLACEHOLDERS` (`sendetermin`, `uhrzeit`, `mediathek`) stay in the draft; `start_publishing` fills them, the broadcast values through `broadcast_values(post)` from the plan of that moment. `registration.Profile.instagram` (migration `registration.0022`) is put first by `collaborators_for`.
- **Instagram cover frame from the reel renderer (4.78.0)**: The renderer status of a reel (`okmq_reel.get_job`) carries `cover_frame`/`cover_ms`, computed by okmq-anchor (`server/app.py` `reel_cover_frame`, mirrored in `src/reel/cover.ts`): the fully shown hook, or for typewriter hooks ("frage") the middle of a 12-frame pause after the question. `tasks._create_reel_post_draft` passes it to `reel_posts.create_draft(..., cover_ms=)`, which sets `ReelPost.thumb_offset_ms` (Instagram `thumb_offset`) on new drafts and on scan-created drafts that still have 0. Before, every reel used frame 0 as cover.
- **Live broadcast date and time (4.77.0)**: `licenses.forms.SuggestedDateTimeField` (a `SplitDateTimeField` with `type=date`/`type=time` inputs, time optional → 00:00) replaces the date-only widget of `CreateLicenseForm`, which had stored every suggested date at midnight. `CreateLicenseForm.clean` requires both parts when `is_live` is set; the create and update templates toggle `required` on both inputs with the live checkbox. `CreateLicenseView.form_invalid` answers AJAX submits with JSON errors (status 400) instead of a page the script reloaded, which had discarded the input.
- **Borrower booking page and request states (4.76.0)**: `ok_tools/templates/rental_dashboard.html` is laid out as three steps (project and period, inventory and rooms, summary with the send button) with a fixed "selected, not booked yet" bar, a not-sent notice and a `beforeunload` warning (`bindBookingGuidance` / `updateBookingGuidance` in `ok_tools/static/js/rental_dashboard.js`), because people mistook a filled selection for a booking. The room dialog mirrors project and purpose (`data-mirror`) and can add the room and send in one click. `rental/user_rentals.py` defines the borrower's groups (active incl. waiting for approval, returned incl. closed, overdue without room-only bookings, cancelled in the last 30 days) for the account start page, the booking page and `api_get_user_rental_details`, which now returns `detail_url` and `RentalRequest.user_status_display`. Approval mails for user requests moved to the Celery task `rental.tasks.send_rental_approval_emails`, queued on commit by `email_approval.queue_approval_emails`, after a booking response took 35–40 s on production; `EMAIL_TIMEOUT` (default 30 s) bounds SMTP and slow bookings are logged.
- **Drafts for already rendered reels (4.75.0)**: Drafts were only created when a render finished (or on the morning of the broadcast through the reel reminder), so reels rendered before Instagram posting was switched on had no post to approve in advance. `reel_posts.drafts_for_existing_reels()` scans the reel output folder (`ToolsConfig.get_reel_output_dir()`) and runs `create_draft` for every video whose broadcast day in the name is today or later and that has no `ReelPost`; the post list offers it as a POST-only button (`admin:tools_reelpost_create_drafts`, needs the add permission). Also fixed: rental pages that load Django's `admin/css/base.css` map its colour variables to the theme tokens in `ok_bootstrap.css`, so odd table rows are no longer white in the dark theme.
- **Chapter versions follow unchanged pages (4.74.0)**: `handbuch/aktualitaet.py --bump` raises `version` and `stand` in `handbuch/kapitel.py` (edited via `ast` positions, line endings kept) for every chapter whose `pfade` have no commits after `stand` and no uncommitted changes; the others are listed for review. Run after raising `VERSION`, so the manual's "written for an older version" note only appears where pages actually changed.
- **Settings chapter and write-only secrets (4.73.0)**: The manual got a second chapter, `handbuch/inhalt/einstellungen.md`, covering every configuration form, reference data, periodic tasks and `.env`-only settings; a test keeps it naming every configuration form. `ok_tools/admin_secrets.py` (`SecretFieldsMixin`, `SecretFieldsInlineMixin`) renders passwords, API keys and tokens as empty password inputs and keeps the stored value when left empty; used by the exchange, planning and tools settings. The notification settings page was redesigned to the card layout of the subscriptions page.
- **Version in the admin (4.72.0)**: `ok_tools/version.py` holds the release version; the sidebar (override of Unfold `helpers/navigation.html` in `ok_tools/templates/unfold/`) shows it with the commit from `BUILD_COMMIT` (written by `update.sh`, the image has no `.git`). The manual compares each chapter's version with it and marks chapters written for an older minor version, so outdated documentation is visible. `handbuch/aktualitaet.py` (host script, reads the registry with `ast`, needs git) compares the files each chapter watches (`pfade`) with the git history after its `stand`, or with the staged files before a commit.
- **In-app manual (4.71.0)**: New app `handbuch`. Chapters are Markdown files in `handbuch/inhalt/` (rendered by `handbuch/render.py`, dependency Markdown==3.7) registered in `handbuch/kapitel.py` with the version and date they were written for, and offered only when their modules are installed. Pages run inside the admin (`admin:handbuch_index`, `admin:handbuch_kapitel`), the menu gets a "Help" section, and the rental top bar links to the matching section. `HandbuchNotiz` keeps notes per chapter that survive updates. The first chapter documents inventory and rental with screenshots in `handbuch/static/handbuch/bilder/`. While writing it, two return bugs were fixed (scan-only returns failed; a scan stored the return on its own) and several dark-theme problems (`handbuch/design-aufgaben.md`).
- **One configuration page (4.70.0)**: `ok_tools/admin.py` lists every registered model with a `get_config()` singleton on `admin:configuration` (plus the notification settings page for superusers), removes those models from the menu in favour of that one entry, and patches their changelist views to redirect to the form of the single row. Modules switched off in the environment are not installed, so they have no card. Archive carriers link license number and title to the license.
- **Instagram posting for reels (4.69.0)**: `tools.ReelPost` holds one post per rendered reel; `tools/reel_posts.py` builds the draft (caption template, broadcast day from the reel name, collab accounts from `tools.InstagramPartner` keyword rules), approves it and runs the publishing steps; `tools/services/instagram.py` is the Graph API client (container, status, publish, permalink, token refresh). Celery tasks `publish_due_reel_posts` (every 5 minutes), `publish_reel_post`, `check_reel_post` and `refresh_instagram_token` are scheduled by `ToolsConfig.sync_instagram_periodic_tasks`. Publishing always needs an approval by someone with `tools.publish_reelpost`, because a post cannot be taken back quietly; failures raise `tools.instagram_post_failed`.
- **Programme mail for newspapers (4.68.0)**: A Planung admin page (`admin:planung_program_mail`, `planung/program_mail_views.py`) builds the weekly "TV Programm" mail for a chosen period from the day plans or from the premieres among the contributions (`planung/services/program_mail_service.py`), lets staff edit, copy or send it, and logs every sent mail in `ProgramMailLog`. Recipients and texts live in `PlanungConfig` (`program_mail_*`, placeholders `{von}`, `{bis}`, `{name}`), so each channel sets its own wording; a change mode uses its own subject template (or a prefix such as "ÄNDERUNG: ") and intro for late corrections. Opened from the Kalenderwochen toolbar, the contributions list (with the filtered period) and the "More" menu next to the day plans (`ProgramMailProxy`).
- **Reserving rooms from the room calendar (4.67.0)**: The day view of the room calendar turns a click or a drag over free slots into a "Reserve room" dialog; the week and month views open the same dialog for a room and day, loading that day's slots from `api/room-schedule/` first (`RoomBookingLauncher` in `rental/static/rental/js/room_calendar.jsx`, wired by `data-book-room` / `data-book-date` attributes). The dialog posts to the wizard's `create_submit`, so a room-only rental is created with the same working-hour and conflict checks. Week and month share one booking query (`_room_calendar_bookings`) that groups bookings by local start day, and their grids use the theme tokens so light and dark mode stay readable.
- **Planning, licenses and admin fixes (4.67.0)**: A planned license can be replaced in place from the day plan (new number, same start time); the Kalenderwochen day plan dialog was reorganised. Licenses get a "Download PDF" list action (ZIP for several). One shared `DateTimeRangeListFilter` (`ok_tools/admin_filters.py`) serves contributions and projects under Django 5; the DISA import date picker works in the Unfold admin; project duration is entered as h:mm. Migration `dashboard 0004` removes stale `UserJourney` foreign keys that blocked deleting rentals and contributions.
- **Archive media and legacy archive import**: Licenses record where their copies live in the physical archive. `ArchiveMedium` (type DVD / master DVD / VHS / master VHS / Sendeband / RAID / other, a text `number` for labels like `140/84`, and a note) links many carriers to one license and many licenses to one carrier, unique per license + type + number. `License` gained `legacy_number` (old archive number as written on the carriers), a staff-only `internal_note` that never leaves the admin, and `external_production` (Fremdbeitrag). The license admin edits carriers inline, filters by carrier type and Fremdbeitrag, and searches legacy, carrier and note fields; a separate "Archivträger" shelf view answers "what is on DVD no. X" by exact number. `import_okdb_stendal` loads the old OK Stendal MyISAM database (dumped to JSON by `deployment/scripts/okdb_dump.py`) into profiles, users, licenses, categories, carriers, broadcasts and optional draft day plans in one transaction with a real dry run; `import_sendearchiv` only attaches carrier and legacy numbers from the Merseburg Sendearchiv to existing licenses and reports ambiguous rows instead of guessing.
- **Low-downtime updates that respect running Celery tasks**: `update.sh` builds the new images while the old containers keep serving and restarts only after Celery is idle: no active or prefetched task and empty `copy`/`download`/`render`/`anchor_render`/`celery` queues, checked twice. While waiting it pauses the long-running queues and prints the running tasks; `OKTOOLS_UPDATE_WAIT_IDLE` bounds the wait (abort keeps the old containers), `--force` skips it. The duplicate post-start migrate/collectstatic steps that raced with the web entrypoint are gone; the script waits for `web` to be healthy and exits non-zero otherwise. Copy and download workers get `stop_grace_period: 30m` for a warm shutdown, and file copies go through a hidden `.part` file that is renamed into place only after verification, so an interrupted copy never leaves a truncated video.
- **Plan copy: new week folder, playout-only sources, removed versions (4.85.1)**: `check_duplicate_before_copy(..., destination_subfolder)` matches a playout copy only by its exact path in the week folder, and `_copy_video_to_storage` no longer moves an identical file out of an older week with `os.rename`. Pass 0 of `_copy_videos_for_plan_unlocked` falls back to `_register_archive_file` (a `<number>_*` file in the archive root without a record, metadata by ffprobe or from an unavailable twin row) and then to `_latest_playout_copy` (newest file in any playout week, archived in Pass 2); a number found nowhere is an error. `source_video_still_there` guards Pass 2 and `_copy_video_to_storage` against versions deleted during the run. Only `critical_errors` (week folder incomplete; archive errors only without playout) raise, so archive trouble no longer stops the broadcast chain.
- **Playout before archive in the planning auto-copy**: The auto-copy that runs when a plan is marked planned used to archive every version of a show before copying its primary into the weekly playout folder, so each large file waited for its archive copy and a hung archive share held up playout. It now runs in passes: all primaries to playout, then all versions to the archive, then the CUSTOM cleanup. The playout copy is kept from taking over the license link, which still ends on the archive copy.
- **Austausch channel discovery and playout age rating**: Austausch finds `<channel> - Austausch` folders itself in the configured search roots (`/`, `BVBM`, …) instead of relying on a hand-kept channel list; the list remains as an optional filter, and the stored channel name never carries the root, so nothing downstream changes. Date folders come from one listing per exchange folder instead of one probe per day, flat exchange folders are picked up, and an admin action or `sync_exchange --full` scans all of them once. `null` in meta.json no longer turns into the string "None", which had aborted the sync on `bundesland_code`, and one failing channel or package no longer stops the rest. `GET /api/v1/media` now tells playout "0+" (youth protection answered "Nein") apart from `null` ("Unbekannt"). The rental admin search matches profile names word by word and rental IDs.
- **Rooms on existing rentals, reopening cancelled ones**: The "Add room" dialog on a rental's detail page works again — the availability API had failed on the offset-less times the dialog sends — and starts with the rental's own period, with the date fields shown before a room is picked. A cancelled rental can be reopened as a draft ("Wiederherstellen") as long as nothing was issued, then edited and confirmed again. Wrong or fuzzy German texts on the rental pages are corrected.
- **License ranges in the admin**: The license list can filter by an inclusive creation-date range and by the license author's current age range. Both filters work together and keep the other active filters when one range is reset; age boundaries are translated into birthday cutoffs so PostgreSQL performs the filtering.
- **Which items still need a barcode label**: `InventoryItem` gained `barcode_attached`, a checkbox next to the location in the change form. The admin list shows it as a column and filters on it, and two bulk actions mark the selected items as labelled or not labelled. A copied item starts unlabelled, since it has a new number. The add form is also prefilled with the next free inventory number, continuing the series of the most recently added item (`InventoryService.suggest_new_inventory_number`), so a new item no longer needs its number typed in.
- **An export that survives a storage that stops answering**: The video copy to the network share went through `shutil.copy2`, which hands the whole transfer to the kernel — a CIFS server that stops answering parked the Celery worker in uninterruptible sleep, with no timeout, no log line, no way to revoke the task and a finite `--concurrency` that a few such exports used up entirely; the `SIGKILL` that eventually landed skipped the cleanup handler and left the partial `.tmp_` file behind. `austausch.services.file_copy` now copies chunk by chunk in a child process whose byte counter the parent watches, kills a copy that has written nothing for five minutes and fails the task with a reason, and reports every chunk — so the export screen shows the real percentage and MB/s instead of jumping straight to "100% · 1 of 1", which is all the network-share branch could ever do since it never called the progress callback. Leftovers older than a day are swept before each run, and "Video file not found" is now split into a missing file, a storage that does not answer and one that reads too slowly. Pressing "Start upload" twice used to queue two tasks with identical arguments that fought over the same source file and wrote two `.tmp_` files into one directory; items are locked per mode in Redis for the duration of the task, a locked item is reported as "already being exported by task …" rather than as an error, its row on the confirm screen is greyed out, and the lock's short TTL is renewed by a heartbeat while the task runs and released by the existing stale-task sweep when the owning worker is gone. Finally, `get_quality_score` puts ARCHIVE 500 million points ahead of PLAYOUT, which no bitrate can outweigh, so the export always read from the archive even when a byte-identical copy sat on the playout NAS reading at 136 MB/s; the quality ranking is unchanged, but the read source is now chosen separately among byte-identical copies (same size, and same checksum where both have one), ranked by measured storage health and verified with a short timed read — `os.path.isfile` cannot tell a healthy share from a hung one. `StorageLocation` gained `last_read_mbps` and `last_health_check`, measured by the hourly auto-scan and by every export, and shown in the admin, so a degrading share is visible before it becomes an incident.
- **An inventory number holds several devices**: Identical devices filed under one inventory number are rows of their own now. `InventoryUnit` carries the serial number, the status, the purchase date and cost and a note; the item keeps what the devices have in common, and a migration moves the existing data over — one device per item, or one per serial number where an item listed several and its quantity agreed. The item's quantity and status follow its devices: the quantity is how many are in stock, the status is "in stock" while any device is, "defect" while any is defective, and the way the rest left the stock once none is left, so both are shown but no longer edited by hand while devices exist. The change form puts the device table and the inspections directly under the first fieldset, and an inspection names the device it was made on. Export columns list the devices' values, the item import writes the devices, and the rental API gained a `units` list while `serial_number` stays as the joined serials of the devices still in the stock. A device can also be retired ("Ausgesondert") rather than written off. Separately, item and room photos need a login instead of staff rights — the pictures on the rental wizard and the user dashboard had been blank for the people they are for — and the wizard's photo lightbox, which shadowed the global it calls and recursed into itself, opens again.
- **Labels describe themselves**: What a label prints is configuration now. `LabelLine` rows give a format its content, row by row, and one layout engine feeds both the label printer and the HTML templates, so a format looks the same on paper and on the roll. The layout everything starts from is inventory number and owner above the bars, then the description, then the location — with the shelf codes ("the 3 of Schrank 3") printed a whole font size larger than the words beside them, which is what makes a label readable from across a room; a house whose locations carry no such codes turns that off. A location that would not fit is shortened rather than cut: the words are abbreviated first ("Schrank" to "Schr."), then levels drop off the front, and the last level with its code always survives. Two defects went with it: the description overprinted the owner, because the printer's fonts advance a third wider than their nominal cell, and the roll stylesheet was receiving German decimal commas, so every font size on a roll label had been falling back to the browser default.
- **Any label size, and an offset for the roll**: Label sizes moved out of the code into `LabelFormat` rows — a name, the millimetres and an optional gap — so a new roll is added in the admin and immediately appears in the print dialog, both for browser printing and for the label printer. The barcode geometry and the type scale are derived from the label's millimetres, interpolated through the two sizes that were tuned by hand, and the narrow bar widens with the label but gives way again when a long inventory number would run over the edge. Two offsets move the printed content away from the top and left edges for a roll that does not sit square under the print head; they trim the usable area rather than displacing the layout, so nothing can be pushed over the opposite edge.
- **Labels sent straight to the label printer**: A TSPL label printer on the network (TSC TE210 and relatives) can be entered in the rental configuration — host, port, resolution, roll gap, density, speed — and the barcode dialog then offers "Send to label printer" for the roll formats. The job is built as TSPL and written to port 9100 directly, carrying `SIZE` and `GAP` with it, so no workstation needs a media size, margin or orientation set up in its own print dialog and every machine produces the same label. The endpoint is staff only, takes the printer address from the configuration rather than the request, and reports an unreachable printer with its address and reason.
- **Roll labels that survive a portrait label printer**: The 51x25 and 70x32 roll layouts can be printed rotated by 90 degrees, chosen with a checkbox next to the format in the inventory admin. Label printers whose media is defined portrait rotated the landscape page on their own, so one label's content was spread over two physical labels; the rotated layout hands the driver a page it does not need to turn. The print stylesheet also zeroes the browser's own page margins explicitly. Separately, the ``Inspection`` table drops the ``device_name`` column left behind on databases restored from an older dump, where its ``NOT NULL`` constraint made every new inspection fail.
- **Reel scope setting and description in the reel reminder**: How far reel notifications reach is now an editorial choice rather than a fixed rule — "premieres and repeats with a Mediathek URL" (the default) or "premieres only" — configured per check on the notification settings page. A repeat without a Mediathek URL stays unreported under either choice, since the reel would have nothing to link to. The daily reel reminder email now carries each licence's description in both the text and HTML bodies, so the social post can be written straight from the mail.
- **Signing a quick issue, youth protection windows, reminders and delegation**: Quick issue opens the signature dialog as soon as the rental exists, with a third "sign on paper" option that offers the issue slips directly — one per owner when a rental mixes them — while signing stays optional. Quick mode refuses a pickup in the past or outside the opening hours, correcting the period instead of letting the backend reject it, and the scan tone became a setting that is off by default. Reel notifications now cover only premieres and repeats that already have a Mediathek URL, since a repeat without one gives the reel nothing to link to. `YouthProtectionWindow` configures per age rating when material may be aired (seeded 20:00/22:00/23:00 to 06:00); planning refuses a day that puts a rated item outside its window, names the allowed time, and marks the row while it can still be moved, handling windows and items that cross midnight. Staff can write their own recurring reminders for obligations the data cannot show, delivered through the new subscribable "Reminders" channel, and hand any action item to a colleague — responsibility moves to one person, the sender keeps a "Delegated" view to see who holds it and take it back, and a delegated item arrives even for someone subscribed to nothing.
- **Scanner-ready rental workflows and orphaned task recovery**: The return page sent the human-readable rental code instead of the numeric primary key, so every barcode scan there failed; scans now work, report errors as readable text, and keep focus in the field. Quick mode replaces the full-account `<select>` with the same type-ahead user search the guided step uses, shows each scanned item's real availability status (In stock / Booked / Reserved / Issued with counts), and allows in-place quantity changes. The German return-receipt email no longer falls back to English. A new `ok_tools.celery_health` sweep asks the live workers which task ids they hold and closes the rest as FAILURE — a worker restarted mid-task previously left `TaskResult` in PROGRESS forever — running from beat every 15 minutes or via `manage.py cleanup_stale_tasks`; it skips itself entirely when no worker answers, so a broker hiccup never fails running tasks. The Celery admin and the export result page now say the task was interrupted instead of showing it as still running, and Austausch export errors name the date range, the numbers rejected by the exchange-flag filter, and the numbers already exported.
- **Automatic Nextcloud downloads and screen board photos**: Files uploaded to Nextcloud are fetched into local storage automatically, exactly once, using the same path and naming as the manual Download button; a config switch disables the automation, a catch-up task covers uploads missed while the download worker was down, and moving or deleting the local copy never re-triggers a download. Licenses marked as screen board (Bildschirmtafel) accept photos (jpg, jpeg, png, webp) through the same upload flow as videos, and the upload endpoint now validates the file type against what the license accepts.
- **Resilient room booking and Austausch recovery**: Room calendars distinguish past slots, prevent selecting them, and link occupied blocks directly to rental details. Period edits validate working hours plus room and inventory conflicts before synchronizing linked room reservations. Austausch imports fall back to synchronized JSON metadata during remote API outages, failed entries expose retry actions, and a later successful attempt resolves the old notification. Missing-cover actions are now limited to premieres without an existing contribution.
- **Sortable rental overview**: Every status view in the rental dashboard can order rows by rental ID, project/user, scheduled time, derived status, or the combined inventory and room count. Header clicks toggle direction while status tabs, search, user/content filters and pagination retain the active ordering through validated query parameters.
- **Interactive admin notification center**: The `notifications` app provides a responsive React work surface matching the rental process UI. It is a human-attention queue rather than a system activity log: a row exists only when staff must decide, perform manual work, be present for another person, or recover automation after its grace period/retries. Rental confirmation, pick-up, return and room-opening obligations follow their domain status; the license → Nextcloud → video → committed plan → Cover/Reel/Live chain exposes only its current blocker; ready reels become posting work on the air date. Successful jobs and ordinary video indexing stay silent, and unlinked-video checks inspect only storage locations explicitly selected in notification settings. Stored actions and technical incidents resolve from current model state for every subscriber, and the Problems card excludes recovered failures. Rich rows expose translated details and object-specific actions, while five overview cards filter today's expectations, new events, open actions, postponed items or active problems. Links open the exact rental, exchange, license, media or planning context. Delivery remains page rendering only: no polling or websockets. Three gate levels stay separate — module flag, per-channel switch and personal subscription — and visibility mirrors `ModelAdmin.has_view_permission`. The JSX bundle is part of the production `build:js` pipeline and is collected with the other static assets during deployment.
- **Photo previews across rental admin, and view-served room photos**: Inventory item photos in the admin open in an in-page lightbox and load a downscaled preview (≈1600 px) rather than the full original; room photos are streamed through a staff-only view (with a cached `?size=thumb` variant) so they render even when nginx runs on a separate VM from the app's media folder. Room and inventory thumbnails now appear across the room calendar (day/week/month) and inventory calendar day view, and every such thumbnail zooms into a full-screen lightbox — matching the item photos on the rental process wizard, where room photos are now zoomable too. When an item or room has several photos, the lightbox is a carousel: arrows, a counter, and Left/Right keys page through them, using one shared lightbox script across the rental frontend and the inventory/room admin. The room calendar day page also gained its localization bundle so its timeline renders in German. The rental dashboard gained working filters: a room/inventory content filter and a user-category filter (users, members, employees, rental-only) that mirrors the rental configuration.
- **Cover / thumbnail generation for videos**: The `media_files.covers` package builds 16:9 cover images (`{number}_cover.jpg`) from a video frame plus license metadata. Selection is driven by editor-configurable admin rules — **Cover-Vorlagenregeln** (`CoverTemplate`) choose a template (Base / Journal / Trailer) by series, category, or channel default; **Cover-Grafiken** (`CoverOverlay`) are uploadable PNG/SVG overlays grouped into pools with text/logo areas; **Cover-Grafikregeln** (`CoverOverlayRule`) map a title/category pattern to a pool or explicit graphics in random or all-variants mode (graphic rules win over template rules). Licenses expose admin actions to generate/regenerate a cover or pick a candidate variant, gated behind `cover_enabled`. When exporting to the exchange server, the export reuses the already-created canonical cover (`{number}_cover.jpg` in the cover output dir — the same one shown as "Cover present" on the export step-2 page) and only auto-generates one into the hand-off directory when none exists; licenses that had no cover are listed as auto-generated on the export result page. Bulk `generate_covers` and `pick_cover` management commands are also available.
- **Inventory item photos and rental frontend gallery**: Inventory items can display photos read from a configurable mounted folder (organized per inventory number), indexed by a periodic scan with cached thumbnails and an SVG placeholder. When enabled in the Rental configuration, item photos appear on the rental process wizard and the user dashboard with a click-to-enlarge lightbox, and rooms support admin-uploaded photos shown on the rental process page.
- **Mediathek URL automation and Reel reminders**: Added daily periodic tasks that queue Mediathek URL refreshes from planning and contribution broadcast data, and made Reel reminder emails retry missing Mediathek URLs for up to one hour before sending with an explicit warning.
- **Reel Studio media selection and preview registration**: Reel Studio can search Media Files by number, supports the `sachlich` hook type, ignores generated reels when prefilling a license source video, and records finished reels as preview clips so they are not treated as full video versions.
- **Freistellung print form with staff signature overlay**: Licenses track `confirmed_at`/`confirmed_by`, the LicensesConfig admin exposes Freistellung text, city, sendezeit, and signature-user settings, and the license PDF overlays the confirming staff member's signature on page 2 when the feature is enabled. Staff users can draw or QR-sign a reusable signature on their user admin page.
- **Django 6 upgrade and dependency refresh**: Upgraded Django from 5.2.7 to 6.0.6, refreshed django-stubs, djangorestframework, django-filter, django-celery-beat, django-celery-results, django-bootstrap-datepicker-plus, asgiref, and many patch/minor Python packages. Docker images rebuilt and migrations verified.
- **Rental return reminders and booking tools**: Rental administrators can configure automatic return reminder emails for issued rentals; each rental records when the automatic reminder was sent so retries only happen after delivery failure. Administrators can also manage equipment sets from the rental UI and use expanded room calendar views for week and month scheduling.
- **Playout metadata import from planning**: The planning "Plan!" action can now POST allowlisted media metadata by filename to an external playout import endpoint configured in the Planning Configuration admin UI, with an optional periodic check for playout files missing metadata.
- **Playout schedule import from planning**: The planning "Plan!" action also sends the day's broadcast schedule (day, start times, item kinds, filenames, youth protection) to a configurable external playout schedule endpoint, supporting video, placeholder (Freistellung), and live item kinds.
- **Anchor programme preview render from planning**: Planned days can be sent to a configurable external anchor renderer; OK Tools now waits for playout copy readiness, queues preview rendering asynchronously, exposes task status polling, and formats the output filename from configuration.
- **Playout API endpoints**: Planning exposes DRF-token-protected endpoints for external playout systems to pull media metadata and schedules and to submit air reports/webhook events. Media items carry `sender`, the media authority from the license owner's profile, in the pull API and in both planning pushes; `GET /api/v1/media` returns one item per filename even when a file has copies in several storages. Both planning pushes also carry `media_id`, the license number as a string, on every schedule row (video, placeholder and live) and every metadata item. `GET /api/v1/media` is paged (`page`, `limit`, `next`), looks records up by license number (`id`) and counts license edits in `updated_since`; `GET /api/v1/schedule` returns the same rows as the schedule push.
- **Rental user selection optimization**: Prioritized initial user fetch for rental process, unified user search endpoints with shared serialization, added tests
- **Austausch visibility rules**: Feed items now respect `allowExchange`/`allowExchangeOtherStates`, compare `bundesland_code` against the local organization config, and support configurable same-state channel exceptions from the exchange admin settings
- **Bundesland metadata compatibility**: Organization configuration now stores the export Bundesland, auto-generates the Bundesland code, and guarantees both fields in license metadata/API payloads
- **Nested metadata normalization**: Austausch imports and admin JSON imports now normalize both flat legacy payloads and nested canonical `organization`/`license` structures, including string boolean handling
- **Rental consumables**: Free-text consumables (cables, memory cards) per rental, checked on return; missing ones stay open on a dedicated page and are reminded to the user by email until returned or written off.
- **Rental working hours and pick lists**: Added DB-backed weekday opening hours, validation for members (staff may book outside the hours), smarter room-booking time selection, and printable pick lists with checklist fields on rental items
- **Program schedule metadata**: Extended the contributions program schedule API and admin example output with `mediathek_url` for published licenses
- **Dashboard and planning UX**: Improved dashboard chart translations/placeholders and kept filtered planning calendar cells hidden from keyboard navigation without breaking table layout
- **Nextcloud chunked upload v2**: Fixed large file export (9GB+) to Nextcloud using proper chunked upload v2 API with MKCOL/PUT/MOVE sequence
- **Mediathek link maintenance**: Added backfill tooling for legacy licenses plus admin rescan workflow improvements and exchange export UX refinements
- **Licenses notifications**: Added a dedicated "mediathek published" email that is sent once when a license receives its first Mediathek URL, including a direct watch link
- **Admin-safe Mediathek refresh**: Manual admin refresh/rescan paths now skip user email delivery to avoid unintended notification bursts
- **Planning module refactor**: Introduced dedicated planning services, reusable templates, and schedule change tracking with expanded tests
- **Planning calendar UI**: Reworked calendar week admin UX (template, CSS, JavaScript) for better readability and interactions
- **Austausch export to server**: Upload video, PDF, JSON (and optional thumbnails) to Nextcloud WebDAV; step-by-step UI and Celery task
- **Austausch API channel mapping**: Per-channel remote OK-Tools API credentials and deterministic license mapping by source channel + contribution ID
- **Metadata API compatibility**: Kept `name` in license metadata API while extending payload fields and import mapping for subtitle, profile, tags, permissions, and youth-protection flags
- **License signature v2 + QR flow**: Added SVG/biometric signature payloads, QR phone signing sessions, and create/update UX with method selection and synchronized signature rendering
- **Rental emails**: HTML templates with booking details and user-facing links
- **User rentals**: New user request detail page and improved request visibility
- **Module configs**: Module-specific configuration models with DB-backed settings and env fallbacks
- **Tools module**: Content-creation utilities (slideshow/video render/audio jobs) with Celery support

---

## System Architecture (C4 Model)

### Level 1: System Context Diagram

```mermaid
graph TB
    User["👤 End Users<br/>(Members & Non-Members)"]
    Admin["👨‍💼 Administrators"]
    ExternalAPI["🔗 External Systems<br/>(PeerTube, NAS Storage)"]
    
    OKTools["🎯 OK-Tools System<br/>(Django Monolith)"]
    
    User -->|Uses| OKTools
    Admin -->|Manages| OKTools
    OKTools -->|Publishes to| ExternalAPI
    OKTools -->|Reads from| ExternalAPI
    
    style OKTools fill:#4A90E2,stroke:#2E5C8A,color:#fff
    style User fill:#50C878,stroke:#2D7A4A,color:#fff
    style Admin fill:#FF6B6B,stroke:#8B3A3A,color:#fff
    style ExternalAPI fill:#FFB84D,stroke:#8B6914,color:#fff
```

**Description**: The system serves as a central hub for managing equipment rentals, inventory, licenses, and media files. It integrates with external systems like PeerTube for video publishing and NAS storage for media file management.

### Level 2: Container Diagram

```mermaid
graph TB
    subgraph "Client Layer"
        Web["🌐 Web Browser<br/>(Django Templates)"]
        API["📱 REST API Clients"]
    end
    
    subgraph "Application Layer"
        Django["🎯 Django Monolith<br/>(Python 3.12+, Django 5.2+)"]
        Celery["⚙️ Celery Workers<br/>(Async Tasks)"]
    end
    
    subgraph "Data Layer"
        PostgreSQL["🗄️ PostgreSQL<br/>(Primary Database)"]
        Redis["⚡ Redis<br/>(Cache & Message Broker)"]
    end
    
    subgraph "External Services"
        NAS["💾 NAS Storage<br/>(Video Archive & Playout)"]
        PeerTube["📺 PeerTube<br/>(Video Publishing)"]
    end
    
    Web -->|HTTP/HTTPS| Django
    API -->|REST API| Django
    Django -->|Query/Update| PostgreSQL
    Django -->|Cache/Session| Redis
    Celery -->|Consume Tasks| Redis
    Celery -->|Query/Update| PostgreSQL
    Django -->|Publish Tasks| Redis
    Django -->|Read/Write| NAS
    Django -->|Publish Videos| PeerTube
    
    style Django fill:#4A90E2,stroke:#2E5C8A,color:#fff
    style Celery fill:#7B68EE,stroke:#4B3A8B,color:#fff
    style PostgreSQL fill:#336791,stroke:#1A3A4A,color:#fff
    style Redis fill:#DC382D,stroke:#8B1F1F,color:#fff
    style NAS fill:#FFB84D,stroke:#8B6914,color:#fff
    style PeerTube fill:#FF6B6B,stroke:#8B3A3A,color:#fff
```

**Description**: 
- **Web Browser**: Serves Django templates for user interface
- **REST API**: Provides programmatic access to system resources
- **Django Monolith**: Core application handling business logic, routing, and orchestration
- **Celery Workers**: Process asynchronous tasks (imports, exports, notifications)
- **PostgreSQL**: Primary relational database for all persistent data
- **Redis**: In-memory data store for caching, sessions, and Celery message broker
- **NAS Storage**: Network-attached storage for video files
- **PeerTube**: External video publishing platform

---

## Django Application Structure

### Core Applications

#### `ok_tools` (Project Root)
- **Purpose**: Main Django project configuration and global utilities
- **Key Components**:
  - `settings.py`: Configuration management (database, cache, Celery, logging)
  - `urls.py`: URL routing configuration
  - `celery.py`: Celery application setup
  - `context_processors.py`: Global template context
  - `admin.py`: Custom admin configurations
  - `views.py`: Global views (home, dashboard)

#### `registration`
- **Purpose**: User authentication, profiles, and membership management
- **Key Models**:
  - `OKUser`: Custom user model with email-based authentication
  - `Profile`: Extended user profile with membership status; `instagram` is the account invited as collab to the author's reels
  - `Notification`: User notifications
- **Key Features**:
  - Email-based authentication
  - User registration and password reset
  - Membership status tracking
  - User profile management

#### `inventory`
- **Purpose**: Equipment inventory management with hierarchical locations
- **Key Models**:
  - `InventoryItem`: Core inventory item with quantity tracking
  - `InventoryUnit`: One physical device under an inventory number (serial number, status, purchase data)
  - `Location`: Hierarchical location tree (Building → Floor → Room)
  - `Category`: Item categorization
  - `Manufacturer`: Equipment manufacturer tracking
  - `Organization`: Equipment owner organization
  - `Inspection`: Electrical safety inspection records
  - `InventoryImport`: Bulk import tracking with Celery integration
  - `AuditLog`: Change tracking for audit purposes
- **Key Features**:
  - Hierarchical location management
  - Availability tracking (reserved, rented quantities)
  - Bulk import/export with error handling
  - Inspection management
  - Barcode label tracking (`barcode_attached` flag, list filter, bulk actions)
  - New items prefilled with the next free inventory number
  - Audit logging for compliance
  - Service layer for business logic (`InventoryService`)

#### `rental`
- **Purpose**: Equipment rental request management and room booking
- **Key Models**:
  - `RentalRequest`: Main rental request with status tracking
  - `RentalItem`: Individual items in a rental request
  - `RentalTransaction`: Transaction log (reserve, issue, return, cancel)
  - `Room`: Room/premises for rental
  - `RoomRental`: Room booking within rental request
  - `EquipmentSet`: Predefined equipment bundles
  - `EquipmentTemplate`: Reusable equipment templates
  - `RentalIssue`: Issue tracking during returns
- **Key Features**:
  - Rental request lifecycle management
  - Equipment availability checking
  - Room scheduling with disabled past slots, direct detail links and conflict-safe period edits
  - Cancelled rentals can be reopened as drafts when nothing was issued
  - Equipment set templates
  - Transaction history tracking
  - Item history page: all rentals, issues, returns and problems of one inventory item (`ItemHistoryView`, queries in `rental/selectors.py`)
  - Service layer for business logic (`RentalService`)
  - Abstract inventory interface (`InventoryServiceInterface`)

#### `dashboard`
- **Purpose**: Analytics and monitoring dashboard
- **Key Components**:
  - `widgets/`: Modular dashboard widgets
  - `api.py`: Dashboard API endpoints
  - `statistics.py`: Statistical calculations
  - `notifications.py`: Alert and notification management
- **Key Features**:
  - Real-time system statistics
  - User activity tracking
  - Inventory status overview
  - Rental metrics
  - Alert management

#### `notifications`
- **Purpose**: Daily summary and event feed for staff inside the Django admin
- **Key Models**:
  - `NotificationEvent`: Stored facts, unique per `dedup_key`
  - `UserNotification`: Per-user action item, closed individually
  - `Subscription`: Which modules or event types a staff member follows
  - `NotificationEventTypeConfig`: Per-channel switch and parameters, synced from the code registry
  - `NotificationConfig`: Singleton (summary time, retention), syncs its own Beat schedule
- **Key Components**:
  - `registry.py` / `event_types.py`: Event types declared in code, no migration per type
  - `checks.py`: Scan implementations returning findings
  - `visibility.py`: Mirrors admin visibility so a subscription never widens access
  - `tasks.py`: Daily scan and retention cleanup
- **Key Features**:
  - A responsive React notification center, reached from the header bell and the admin menu; the admin start page carries no summary block
  - Entries that describe one piece of work hand over the form that does it: a planned production without a reel links straight into the prefilled Reel Studio
  - Interactive overview cards, rich event details, a bottom drawer and a prominent live-expectations panel
  - Object-specific action links into license, rental, media, exchange and planning workflows
  - Facts stored, expectations recomputed on render and never stored
  - Three separate gate levels: settings flag, channel switch, personal subscription
  - Subscription presets instead of Django groups
  - Twenty-four event types across rental, licenses, media_files, austausch, planung, registration, tools and system, all declared in code
  - Missing-cover action items are limited to premieres: licenses not on air on an earlier day (airings imported ahead from DISA do not count)
  - Filters (module, type, date range, age) with bulk actions, plus postponing until tomorrow and permanent suppression per object
  - Adoption report (`stats.py`, admin page and `notification_stats` command) built only from data the feature already records

#### `licenses`
- **Purpose**: Media license management
- **Key Models**:
  - `License`: License records with metadata
  - `SigningSession`: QR/phone signing session (token, status, expiry, signature payload, e-mail recipient and time)
  - `MediathekVideo` / `MediathekDay`: a release's PeerTube video (views so far, length, share watched to the end) and its viewers and seconds watched per day
- **Key Services**:
  - `services/signing.py`: session lifetime from `LicensesConfig`, long links for one license, e-mailed signing links, revocation
  - `services/mediathek_stats.py`: PeerTube login of the channel owner (password grant once, tokens in `LicensesConfig`, renewed on every run), nightly collection (`tasks.collect_mediathek_stats`), `period()` and `overview()` for the admin list, dashboard and release page
- **Key Features**:
  - License tracking
  - License export functionality
  - License filtering and search

#### `contributions`
- **Purpose**: User contribution tracking
- **Key Models**:
  - `Contribution`: User contribution records
- **Key Features**:
  - Contribution logging
  - DISA import integration
  - Contribution statistics

#### `projects`
- **Purpose**: Media project management
- **Key Models**:
  - `Project`: Project records
- **Key Features**:
  - Project tracking
  - ICS export for calendar integration

#### `media_files`
- **Purpose**: Video and audio file management
- **Key Features**:
  - File organization
  - Archive and playout path management
  - Duplicate detection
  - Auto-scanning and copying
  - Cover/thumbnail generation (`covers` package) with editor-configurable templates, graphic overlays, and selection rules
  - Network shares and disks mounted by the server from the admin (`storage_mounts.py`, `storage_agent_api.py`, host agent `deployment/storage/oktools-storage.py`)

#### `planung`
- **Purpose**: Planning and scheduling
- **Key Features**:
  - Event planning
  - Schedule management
  - Manual and automatic time positioning with overlap protection
  - Multi-day video support with day offset display
  - Asynchronous playout copy tracking and anchor programme preview rendering
  - Weekly programme mail (build, copy, send, log) from day plans or contribution premieres

#### `beitraege`
- **Purpose**: Posts with photos for Instagram, Facebook and the WordPress website (optional, `BEITRAEGE_ENABLED`)
- **Key Features**:
  - Mobile page to write a post, topics with hashtags/signatures/approvers, one text per platform
  - Approval by approvers of the topic or of every topic, from the admin or a personal mail link on the phone
  - Publishing per platform with its own status: Instagram photo/carousel, Facebook page post, WordPress REST
  - Approvers correct posts themselves (also from the mail link), take an approval back, withdraw published posts per platform
  - Installable as a PWA (manifest, service worker, Android share target for photos)

#### `rueckblick`
- **Purpose**: Year in review for everybody with broadcasts in the year, or with new releases, rentals or room bookings when the channel does not count broadcasts (`count_broadcasts`) (optional, `RUECKBLICK_ENABLED`, needs licenses)
- **Key Features**:
  - Numbers per user and year from broadcasts, rentals, room bookings and media library views (`selectors.py`), cards built in `cards.py`
  - Film frames from the archive's video files or the media library, media library numbers from a PeerTube export or its public API (`services/media.py`, `manage.py rueckblick_mediathek`)
  - PNG cards rendered with Pillow in two formats (9:16, 16:9), kept in `media/.rueckblick/` and served only by the personal links
  - Pages per format (`story/` full screen, `wide/`) with share/download, ZIP, dashboard banner, mail with the three links; admin buttons start Celery jobs

#### `handbuch`
- **Purpose**: In-app manual for the staff
- **Key Features**:
  - Chapters as Markdown files (`handbuch/inhalt/`) with screenshots, version and date per chapter; a note when the installed version is newer
  - Notes per chapter kept in the database (`HandbuchNotiz`)
  - "Help" menu section and links from the rental top bar

#### `tools`
- **Purpose**: Production helpers (optional, `TOOLS_ENABLED`)
- **Key Features**:
  - Video slideshow generator and audio normalisation (Celery jobs)
  - Reel Studio front end for the external reel renderer, daily reel reminder
  - Instagram posting: post drafts for rendered reels, approval, publishing through the Graph API, collab partners
  - The same reels on the Facebook page after Instagram (Reels Publishing API, `services/facebook.py`)

---

## Architectural Patterns

### 1. Service Layer Pattern

The application implements a **Service Layer** to separate business logic from views and models.

#### Purpose
- Encapsulate complex business logic
- Provide reusable business operations
- Enable easier testing and maintenance
- Decouple views from models

#### Implementation

**Inventory Service** (`inventory/services/inventory_service.py`):
```python
class InventoryService:
    @staticmethod
    def get_inventory_items_with_availability() -> List[Dict]:
        """Get all items with availability information"""
        
    @staticmethod
    def create_inventory_item(...) -> InventoryItem:
        """Create new inventory item with validation"""
        
    @staticmethod
    def import_inventory_data(request, file, import_obj) -> Dict:
        """Import items from Excel/CSV with error handling"""
```

**Rental Service** (`rental/services/rental_service.py`):
```python
class RentalService:
    @staticmethod
    def get_available_quantity_for_period(...) -> int:
        """Calculate available quantity for time period"""
        
    @staticmethod
    def create_rental_request(...) -> RentalRequest:
        """Create rental request with validation"""
        
    @staticmethod
    def check_room_availability(...) -> bool:
        """Check room availability for time period"""
```

#### Benefits
- Business logic is testable and reusable
- Views remain thin and focused on HTTP handling
- Easy to add new features without modifying models
- Clear separation of concerns

### 2. Event-Driven Architecture

The system uses **events** for asynchronous communication between modules, particularly between `rental` and `inventory`.

#### Purpose
- Decouple modules from direct dependencies
- Enable asynchronous processing
- Support future microservices transition
- Improve system scalability

#### Implementation

**Event System** (`inventory/events.py`):
```python
# Events are triggered when inventory state changes
# Example: When an item is rented, an event is published
# Subscribers (like rental module) can react to these events
```

**Celery Tasks** (`inventory/tasks.py`):
```python
@shared_task
def process_inventory_import_task(import_id):
    """Asynchronously process inventory import"""
    
@shared_task
def update_inventory_quantities():
    """Periodically update inventory quantities"""
```

#### Benefits
- Modules can evolve independently
- Asynchronous processing improves responsiveness
- Easy to add new event subscribers
- Supports future transition to microservices

### 3. Abstract Interface Pattern

The **InventoryServiceInterface** provides an abstraction layer for inventory operations.

#### Purpose
- Decouple rental module from inventory implementation
- Support multiple implementations (direct calls, API calls)
- Enable future transition to microservices
- Improve testability

#### Implementation

**Interface Definition** (`rental/services/inventory_service_interface.py`):
```python
class InventoryServiceInterface(ABC):
    @abstractmethod
    def get_item_by_id(self, item_id: int) -> Optional[Dict[str, Any]]:
        """Get item information by ID"""
        
    @abstractmethod
    def check_availability(self, item_id: int, quantity: int) -> Tuple[bool, str]:
        """Check item availability"""
        
    @abstractmethod
    def can_user_access_item(self, user_id: int, item_id: int) -> bool:
        """Check user access to item"""
```

**Implementations**:
- `DirectInventoryService`: Direct model calls (current)
- `ApiInventoryService`: REST API calls (future)

#### Benefits
- Rental module doesn't depend on inventory models
- Easy to switch implementations
- Supports testing with mock implementations
- Prepares for microservices architecture

### 4. Repository Pattern (Implicit)

Models use Django ORM with custom managers for data access.

#### Example
```python
class LocationManager(models.Manager):
    def get_by_path(self, path_str: str):
        """Get location by hierarchical path"""
        
    def create_by_path(self, path_str: str):
        """Create location chain by path"""
```

### 5. Audit Logging Pattern

All inventory changes are tracked for compliance and debugging.

#### Implementation
```python
@receiver(post_save, sender=InventoryItem)
def inventory_item_save_handler(sender, instance, created, **kwargs):
    """Create audit log entry on item change"""
    AuditLog.objects.create(
        model_name="InventoryItem",
        object_id=str(instance.pk),
        action="created" if created else "updated",
        changes=changes,
        user=get_current_user()
    )
```

---

## Technology Stack

### Backend Framework
- **Django 5.2+**: Web framework
- **Django REST Framework**: REST API development
- **Python 3.12+**: Programming language

### Database & Caching
- **PostgreSQL 12+**: Primary relational database
- **Redis 6+**: Caching, sessions, and message broker
- **django-redis**: Django cache backend for Redis

### Asynchronous Processing
- **Celery 5+**: Distributed task queue
- **Redis**: Message broker for Celery

### API & Serialization
- **Django REST Framework**: REST API framework
- **djangorestframework-filters**: Advanced filtering
- **django-filter**: Query parameter filtering

### File Handling
- **openpyxl**: Excel file processing
- **django-import-export**: Data import/export
- **tablib**: Tabular data handling

### Monitoring & Logging
- **django-prometheus**: Prometheus metrics
- **python-json-logger**: JSON logging
- **django-extensions**: Development utilities

### Frontend
- **Bootstrap 5.3+**: CSS framework
- **Bootstrap Icons 1.11+**: Icon library
- **Django Templates**: Server-side rendering
- **Crispy Forms**: Form rendering

### Security & Authentication
- **django-cors-headers**: CORS handling
- **whitenoise**: Static file serving
- **django-admin-searchable-dropdown**: Admin enhancements

### Development & Testing
- **pytest**: Testing framework
- **pytest-django**: Django testing utilities
- **coverage**: Code coverage measurement
- **mypy**: Static type checking
- **pre-commit**: Git hooks for code quality

### Deployment
- **Gunicorn**: WSGI application server
- **Nginx**: Reverse proxy and web server
- **Docker**: Containerization
- **Docker Compose**: Multi-container orchestration

---

## Development Setup Guide

### Prerequisites
- Python 3.9+
- PostgreSQL 12+
- Redis 6+
- Git

### Installation Steps

#### 1. Clone Repository
```bash
git clone <repository-url>
cd ok_tools_dev
```

#### 2. Create Virtual Environment
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

#### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

#### 4. Configure Environment
```bash
# Copy example configuration
cp deployment/docker/docker-production.cfg.example .env

# Edit .env with your settings
# Required settings:
# - OKTOOLS_CONFIG_FILE: Path to configuration file
# - DJANGO_SETTINGS_MODULE: Django settings module
# - DATABASE_URL: PostgreSQL connection string
# - REDIS_URL: Redis connection string
```

#### 5. Create Configuration File
```bash
# Create configuration file (e.g., config.cfg)
[django]
secret_key = your-secret-key-here
debug = False
allowed_hosts = localhost,127.0.0.1
db_name = ok_tools
db_user = postgres
db_pw = password
db_host = localhost
db_port = 5432

[organization]
name = Offener Kanal Merseburg-Querfurt e.V.
short_name = OK Merseburg
website = https://okmq.de
email = info@okmq.de
```

#### 6. Initialize Database
```bash
python manage.py migrate
python manage.py createsuperuser
```

#### 7. Load Initial Data (Optional)
```bash
python manage.py loaddata initial_data.json
```

#### 8. Collect Static Files
```bash
python manage.py collectstatic --noinput
```

#### 9. Run Development Server
```bash
# Terminal 1: Django development server
python manage.py runserver

# Terminal 2: Celery worker
celery -A ok_tools worker -l info

# Optional: isolate long downloads from quick tasks
celery -A ok_tools worker -l info -Q download --concurrency=1

# Optional: isolate storage-heavy video copy jobs
celery -A ok_tools worker -l info -Q copy --concurrency=1

# Optional: run anchor preview render chains on the external renderer worker
celery -A ok_tools worker -l info -Q anchor_render --concurrency=1

# Terminal 3: Celery beat (for scheduled tasks)
celery -A ok_tools beat -l info
```

### Running Tests
```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=.

# Run specific app tests
pytest inventory/tests/
pytest rental/tests/
```

### Code Quality
```bash
# Type checking
mypy .

# Code formatting
black .

# Import sorting
isort .

# Linting
flake8 .

# Pre-commit hooks
pre-commit run --all-files
```

### Docker Setup (Alternative)
```bash
# Build and run with Docker Compose
docker-compose up -d

# Run migrations
docker-compose exec web python manage.py migrate

# Create superuser
docker-compose exec web python manage.py createsuperuser
```

### Accessing the Application
- **Web Interface**: http://localhost:8000
- **Admin Interface**: http://localhost:8000/admin
- **API Documentation**: http://localhost:8000/api/
- **Prometheus Metrics**: http://localhost:8000/prometheus/ (production nginx restricts this path to private networks)

### Common Development Tasks

#### Creating a New Django App
```bash
python manage.py startapp myapp
```

#### Running Migrations
```bash
# Create migrations
python manage.py makemigrations

# Apply migrations
python manage.py migrate

# Show migration status
python manage.py showmigrations
```

#### Creating Fixtures
```bash
# Export data
python manage.py dumpdata app_name > fixtures/data.json

# Load data
python manage.py loaddata fixtures/data.json
```

#### Debugging
```bash
# Django shell
python manage.py shell

# Database shell
python manage.py dbshell

# Print SQL queries
python manage.py sqlmigrate app_name migration_name
```

---

## Key Architectural Decisions

### 1. Monolithic Architecture
**Decision**: Keep as Django monolith rather than microservices
**Rationale**: 
- Simpler deployment and maintenance
- Easier development and debugging
- Sufficient for current scale
- Service layer and interfaces prepare for future transition

### 2. PostgreSQL as Primary Database
**Decision**: Use PostgreSQL for all persistent data
**Rationale**:
- ACID compliance for data integrity
- Advanced features (JSON, hierarchical queries)
- Excellent Django support
- Suitable for complex queries

### 3. Redis for Caching and Message Broker
**Decision**: Use Redis for both caching and Celery message broker
**Rationale**:
- High performance
- Simple configuration
- Supports both use cases
- Good Django integration

### 4. Celery for Asynchronous Tasks
**Decision**: Use Celery for long-running operations
**Rationale**:
- Handles bulk imports/exports
- Improves user experience
- Enables scheduled tasks
- Scales horizontally

### 5. Service Layer Pattern
**Decision**: Implement service layer for business logic
**Rationale**:
- Separates concerns
- Improves testability
- Enables code reuse
- Prepares for API-first development

### 6. Abstract Inventory Interface
**Decision**: Use abstract interface for inventory access
**Rationale**:
- Decouples rental from inventory
- Supports multiple implementations
- Enables testing with mocks
- Prepares for microservices

---

## Future Roadmap

### Short Term (1-3 months)
- [ ] Implement comprehensive API documentation (OpenAPI/Swagger)
- [ ] Add more unit and integration tests
- [ ] Implement advanced caching strategies
- [ ] Add real-time notifications with WebSockets

### Medium Term (3-6 months)
- [ ] Implement GraphQL API as alternative to REST
- [ ] Add advanced analytics and reporting
- [ ] Implement full-text search with Elasticsearch
- [ ] Add mobile app support

### Long Term (6+ months)
- [ ] Transition to microservices architecture
- [ ] Implement event sourcing
- [ ] Add machine learning for recommendations
- [ ] Implement distributed tracing

---

## References & Resources

### Django Documentation
- [Django Official Documentation](https://docs.djangoproject.com/)
- [Django REST Framework](https://www.django-rest-framework.org/)
- [Celery Documentation](https://docs.celeryproject.org/)

### Architecture Patterns
- [C4 Model](https://c4model.com/)
- [Service Layer Pattern](https://martinfowler.com/eaaCatalog/serviceLayer.html)
- [Event-Driven Architecture](https://martinfowler.com/articles/201701-event-driven.html)

### Project-Specific Documentation
- See `architecture/` directory for detailed reports on:
  - Celery integration
  - Event-driven implementation
  - Inventory service interface design
  - Type hints implementation
  - Security enhancements

---

## Contact & Support

For questions about the architecture or development setup, please refer to:
- Project README: `README.rst`
- Deployment guides: `deployment/README.md`
- Architecture reports: `architecture/` directory

**Last Updated**: 13 August 2026
**Version**: 1.6

## API Documentation

The system provides automated API documentation using `drf-spectacular` which generates OpenAPI 3.0 schemas.

### Endpoints

- **Schema**: `/api/schema/` - Provides the OpenAPI 3.0 schema in JSON format
- **Swagger UI**: `/api/schema/swagger-ui/` - Interactive API documentation with request/response testing
- **ReDoc**: `/api/schema/redoc/` - Alternative API documentation view with a clean, organized layout

These endpoints provide comprehensive documentation for all REST API endpoints in the system, including the inventory, rental, licenses, and dashboard APIs.
