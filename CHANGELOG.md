# Changelog

Notable changes to rolecrawl (agentic-job-scout before version 3), newest first. Versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html): a major version changes something you have to act on, a minor version adds features, and a patch fixes bugs.

After 2.0.0, [release-please](https://github.com/googleapis/release-please) writes each entry from the commit messages, under the headings [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) uses, and the release pull request is where an entry gets tidied before it's published. What's changed since the last release is in the open release pull request.

## [5.17.6](https://github.com/sgarciagallego/rolecrawl/compare/v5.17.5...v5.17.6) (2026-12-26)


### Fixed

* **add:** let a damaged file stop only the advert that needs it, and say where to read what to do ([170bd04](https://github.com/sgarciagallego/rolecrawl/commit/170bd04ace23db4a2b879db12b5854c434826346))
* **add:** say until when a site asked rolecrawl to wait, and how to go ahead at once ([37f4a2b](https://github.com/sgarciagallego/rolecrawl/commit/37f4a2b4e7561fe074831611d74941be20abbc9d))
* **direct:** leave a site alone for as long as it asked, in a run, in the watcher and after a restart ([37f4a2b](https://github.com/sgarciagallego/rolecrawl/commit/37f4a2b4e7561fe074831611d74941be20abbc9d))
* **direct:** look again for a company's own job board when a site could not be asked ([37f4a2b](https://github.com/sgarciagallego/rolecrawl/commit/37f4a2b4e7561fe074831611d74941be20abbc9d))
* **discover:** leave a site alone that asked the run for fewer requests ([364d454](https://github.com/sgarciagallego/rolecrawl/commit/364d454e5da8a820930cb2127a6b5de73fb51091))
* **draft:** start a draft while the watcher looks at the same role ([364d454](https://github.com/sgarciagallego/rolecrawl/commit/364d454e5da8a820930cb2127a6b5de73fb51091))
* **run:** ask a site for its robots.txt only once the rest that it asked for is over ([9bba078](https://github.com/sgarciagallego/rolecrawl/commit/9bba078869500eee458243e56b0d5c2dc2197906))
* **run:** fetch again what a site said when the saved copy is damaged, and not blame the internet connection ([170bd04](https://github.com/sgarciagallego/rolecrawl/commit/170bd04ace23db4a2b879db12b5854c434826346))
* **run:** give up on a site after two minutes, however it spends them ([9bba078](https://github.com/sgarciagallego/rolecrawl/commit/9bba078869500eee458243e56b0d5c2dc2197906))
* **run:** keep a role whose only low sum may be for relocation ([1acb95b](https://github.com/sgarciagallego/rolecrawl/commit/1acb95bb0203eef7755a537bbca8ac1d8877c214))
* **run:** keep a role whose pay only says where it starts, such as "from £50,000" ([4562b0f](https://github.com/sgarciagallego/rolecrawl/commit/4562b0ff5b130438065b496b7e8eee6a4b367898))
* **run:** keep to a site's pace and rules when an address writes out its usual port ([9bba078](https://github.com/sgarciagallego/rolecrawl/commit/9bba078869500eee458243e56b0d5c2dc2197906))
* **run:** let a fully remote role on Teamtailor pass as remote ([4562b0f](https://github.com/sgarciagallego/rolecrawl/commit/4562b0ff5b130438065b496b7e8eee6a4b367898))
* **run:** name a mistake in your own places, hosts or market pay list before any work starts ([364d454](https://github.com/sgarciagallego/rolecrawl/commit/364d454e5da8a820930cb2127a6b5de73fb51091))
* **run:** never connect to the port of another service, such as email's ([9bba078](https://github.com/sgarciagallego/rolecrawl/commit/9bba078869500eee458243e56b0d5c2dc2197906))
* **run:** never fetch from this computer or its own IPv6 network, public addresses included ([9bba078](https://github.com/sgarciagallego/rolecrawl/commit/9bba078869500eee458243e56b0d5c2dc2197906))
* **run:** no longer blame your internet connection when the job boards ask for fewer requests ([37f4a2b](https://github.com/sgarciagallego/rolecrawl/commit/37f4a2b4e7561fe074831611d74941be20abbc9d))
* **run:** read pay by the month or the hour on a company's careers page ([1acb95b](https://github.com/sgarciagallego/rolecrawl/commit/1acb95bb0203eef7755a537bbca8ac1d8877c214))
* **run:** read the whole advert on Lever and Pinpoint, with the benefits and the closing part ([4562b0f](https://github.com/sgarciagallego/rolecrawl/commit/4562b0ff5b130438065b496b7e8eee6a4b367898))
* **run:** review a role once, also when it comes through a job feed first ([4562b0f](https://github.com/sgarciagallego/rolecrawl/commit/4562b0ff5b130438065b496b7e8eee6a4b367898))
* **run:** review an advert once when a job feed links to the employer's own page ([1acb95b](https://github.com/sgarciagallego/rolecrawl/commit/1acb95bb0203eef7755a537bbca8ac1d8877c214))
* **run:** say that a job board refused, and do not take that for a lost connection ([364d454](https://github.com/sgarciagallego/rolecrawl/commit/364d454e5da8a820930cb2127a6b5de73fb51091))
* **run:** say what time the pay on Pinpoint and HiBob is for ([4562b0f](https://github.com/sgarciagallego/rolecrawl/commit/4562b0ff5b130438065b496b7e8eee6a4b367898))
* **run:** show the pay of a role on Recruitee, and whether it is hybrid or on site ([4562b0f](https://github.com/sgarciagallego/rolecrawl/commit/4562b0ff5b130438065b496b7e8eee6a4b367898))
* **run:** show when an advert closes, where its job board says so ([4562b0f](https://github.com/sgarciagallego/rolecrawl/commit/4562b0ff5b130438065b496b7e8eee6a4b367898))
* **run:** take an answer that was cut short for none, and not for a whole page ([9bba078](https://github.com/sgarciagallego/rolecrawl/commit/9bba078869500eee458243e56b0d5c2dc2197906))
* **run:** take no more memory than its own size for an answer that comes in tiny pieces ([9bba078](https://github.com/sgarciagallego/rolecrawl/commit/9bba078869500eee458243e56b0d5c2dc2197906))
* **run:** take no sum towards relocation, a sign-on or a referral for the salary ([4562b0f](https://github.com/sgarciagallego/rolecrawl/commit/4562b0ff5b130438065b496b7e8eee6a4b367898))
* **run:** tell how long a role on Workday has been open, and in which country it is ([4562b0f](https://github.com/sgarciagallego/rolecrawl/commit/4562b0ff5b130438065b496b7e8eee6a4b367898))
* **status:** keep apart the stops of two computers that share a vault ([#550](https://github.com/sgarciagallego/rolecrawl/issues/550)) ([39e499c](https://github.com/sgarciagallego/rolecrawl/commit/39e499ca6af60c396a497380584cf70ff769d5ba)), refs [#548](https://github.com/sgarciagallego/rolecrawl/issues/548)
* **status:** name a damaged file, and a job board of your own that no run can read, before a run stops ([170bd04](https://github.com/sgarciagallego/rolecrawl/commit/170bd04ace23db4a2b879db12b5854c434826346))
* **status:** name a saved file that holds nothing of use, or is in another encoding ([364d454](https://github.com/sgarciagallego/rolecrawl/commit/364d454e5da8a820930cb2127a6b5de73fb51091))
* **watch:** use a change to any list of your own without a restart ([364d454](https://github.com/sgarciagallego/rolecrawl/commit/364d454e5da8a820930cb2127a6b5de73fb51091))
* **watch:** use your own places.toml as soon as you change it ([170bd04](https://github.com/sgarciagallego/rolecrawl/commit/170bd04ace23db4a2b879db12b5854c434826346))

## [5.17.5](https://github.com/sgarciagallego/rolecrawl/compare/v5.17.4...v5.17.5) (2026-12-26)


### Fixed

* **add:** stop for a damaged file before the AI is paid, and name it on the card ([da7457e](https://github.com/sgarciagallego/rolecrawl/commit/da7457e8abac0a2623f43dc9de622b21f633fe62))
* **direct:** take a link for a company's job board only when it leads to that platform ([da7457e](https://github.com/sgarciagallego/rolecrawl/commit/da7457e8abac0a2623f43dc9de622b21f633fe62))
* **run:** say what is wrong in your own companies.json, and on which line ([da7457e](https://github.com/sgarciagallego/rolecrawl/commit/da7457e8abac0a2623f43dc9de622b21f633fe62))
* **run:** say which line your own country lacks in your places.toml ([da7457e](https://github.com/sgarciagallego/rolecrawl/commit/da7457e8abac0a2623f43dc9de622b21f633fe62))
* **status:** call a stop for a mistaken list over once that list is right, and only where it stopped ([da7457e](https://github.com/sgarciagallego/rolecrawl/commit/da7457e8abac0a2623f43dc9de622b21f633fe62))
* **status:** keep trying the alert about a mistaken list until it reaches you ([da7457e](https://github.com/sgarciagallego/rolecrawl/commit/da7457e8abac0a2623f43dc9de622b21f633fe62))
* **status:** name the folder when your account cannot open the one with your own lists ([da7457e](https://github.com/sgarciagallego/rolecrawl/commit/da7457e8abac0a2623f43dc9de622b21f633fe62))
* **status:** send one alert when a run and the watcher meet the same mistake at once ([da7457e](https://github.com/sgarciagallego/rolecrawl/commit/da7457e8abac0a2623f43dc9de622b21f633fe62))

## [5.17.4](https://github.com/sgarciagallego/rolecrawl/compare/v5.17.3...v5.17.4) (2026-12-26)


### Fixed

* **status:** say when a mistake in your own list stops a run or the watcher ([#516](https://github.com/sgarciagallego/rolecrawl/issues/516)) ([7b265f9](https://github.com/sgarciagallego/rolecrawl/commit/7b265f970743971db57c1ced5f3994dc86f5d9e7)), refs [#507](https://github.com/sgarciagallego/rolecrawl/issues/507)

## [5.17.3](https://github.com/sgarciagallego/rolecrawl/compare/v5.17.2...v5.17.3) (2026-12-26)


### Fixed

* **cli:** stop quietly when nobody reads the rest of an answer ([#513](https://github.com/sgarciagallego/rolecrawl/issues/513)) ([124232a](https://github.com/sgarciagallego/rolecrawl/commit/124232a0da1b353dd2ebddd5262d14ff388c6317)), refs [#510](https://github.com/sgarciagallego/rolecrawl/issues/510)
* **files:** name a currency's pattern that cannot be searched with, where every command stopped as if by a fault ([4646dc1](https://github.com/sgarciagallego/rolecrawl/commit/4646dc11374f4615a0e79aaea33ab4fa63b9c9b8))
* **status:** name a mistake in any of your own lists, and show the rest ([4646dc1](https://github.com/sgarciagallego/rolecrawl/commit/4646dc11374f4615a0e79aaea33ab4fa63b9c9b8))

## [5.17.2](https://github.com/sgarciagallego/rolecrawl/compare/v5.17.1...v5.17.2) (2026-12-26)


### Fixed

* **figures:** never show a learning or gym budget as the pay ([#491](https://github.com/sgarciagallego/rolecrawl/issues/491)) ([137ac96](https://github.com/sgarciagallego/rolecrawl/commit/137ac966a0ba036acd65d1a1ed033c5d466612b9)), refs [#490](https://github.com/sgarciagallego/rolecrawl/issues/490)
* **files:** name an entry of your own list that lacks a line or has another form ([8618cd2](https://github.com/sgarciagallego/rolecrawl/commit/8618cd2b94bc7a472be2a3e27a155fe62258c64c))
* **init:** keep every backup of your settings, even two of the same second ([8618cd2](https://github.com/sgarciagallego/rolecrawl/commit/8618cd2b94bc7a472be2a3e27a155fe62258c64c))
* **llm:** find a mistake in your own prices before an answer is paid for ([8618cd2](https://github.com/sgarciagallego/rolecrawl/commit/8618cd2b94bc7a472be2a3e27a155fe62258c64c))

## [5.17.1](https://github.com/sgarciagallego/rolecrawl/compare/v5.17.0...v5.17.1) (2026-12-26)


### Fixed

* **files:** name the part that is missing from your own copy of a list ([#487](https://github.com/sgarciagallego/rolecrawl/issues/487)) ([1782417](https://github.com/sgarciagallego/rolecrawl/commit/1782417bf54f2d5188fe909e2c38a4775faa3015)), refs [#486](https://github.com/sgarciagallego/rolecrawl/issues/486)
* **init:** keep what a running watcher saves while init renames cards ([#484](https://github.com/sgarciagallego/rolecrawl/issues/484)) ([7c9ced2](https://github.com/sgarciagallego/rolecrawl/commit/7c9ced27ea7a88ea8ee98fbd098e1e3c02ff334d)), refs [#483](https://github.com/sgarciagallego/rolecrawl/issues/483)

## [5.17.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.16.4...v5.17.0) (2026-12-26)


### Added

* **notes:** give every note the same headings in the same order ([#468](https://github.com/sgarciagallego/rolecrawl/issues/468)) ([e91ed78](https://github.com/sgarciagallego/rolecrawl/commit/e91ed786e7a2d811d65bbfb31fab88965eb3267b)), refs [#467](https://github.com/sgarciagallego/rolecrawl/issues/467)


### Fixed

* **ai:** use the answers that ChatGPT gives through Codex ([#470](https://github.com/sgarciagallego/rolecrawl/issues/470)) ([f8350a4](https://github.com/sgarciagallego/rolecrawl/commit/f8350a4a6c19fdab194d103edb439ff99f2d574e)), refs [#469](https://github.com/sgarciagallego/rolecrawl/issues/469)

## [5.16.4](https://github.com/sgarciagallego/rolecrawl/compare/v5.16.3...v5.16.4) (2026-12-25)


### Fixed

* **collect:** read adverts on Personio in the language they are written in ([#458](https://github.com/sgarciagallego/rolecrawl/issues/458)) ([d56cf6b](https://github.com/sgarciagallego/rolecrawl/commit/d56cf6bb0050b31c700c8480db191d9ce5a72753)), refs [#455](https://github.com/sgarciagallego/rolecrawl/issues/455) [#459](https://github.com/sgarciagallego/rolecrawl/issues/459)
* **draft:** have the AI mend a draft that gives a tool the years of your whole career ([#462](https://github.com/sgarciagallego/rolecrawl/issues/462)) ([ab41edb](https://github.com/sgarciagallego/rolecrawl/commit/ab41edb3ecf89c17eaf20bab7535d653d508febd)), refs [#460](https://github.com/sgarciagallego/rolecrawl/issues/460)

## [5.16.3](https://github.com/sgarciagallego/rolecrawl/compare/v5.16.2...v5.16.3) (2026-12-25)


### Fixed

* **collect:** read the job boards you follow first, and ask a busy one twice ([#454](https://github.com/sgarciagallego/rolecrawl/issues/454)) ([62cba2d](https://github.com/sgarciagallego/rolecrawl/commit/62cba2d01d77ce4ee7357c36b68cb7632037a73b)), refs [#453](https://github.com/sgarciagallego/rolecrawl/issues/453)

## [5.16.2](https://github.com/sgarciagallego/rolecrawl/compare/v5.16.1...v5.16.2) (2026-12-25)


### Fixed

* **run:** go on from the finished reviews of a run that was stopped ([9158bf4](https://github.com/sgarciagallego/rolecrawl/commit/9158bf4d62849e5a61f7decabe39321a99e80245)), refs [#446](https://github.com/sgarciagallego/rolecrawl/issues/446)
* **terminal:** say what to do when a saved file is damaged or the disk fails ([9158bf4](https://github.com/sgarciagallego/rolecrawl/commit/9158bf4d62849e5a61f7decabe39321a99e80245)), refs [#447](https://github.com/sgarciagallego/rolecrawl/issues/447)
* **tracker:** keep what you type in a note while rolecrawl changes it ([9158bf4](https://github.com/sgarciagallego/rolecrawl/commit/9158bf4d62849e5a61f7decabe39321a99e80245)), refs [#448](https://github.com/sgarciagallego/rolecrawl/issues/448)

## [5.16.1](https://github.com/sgarciagallego/rolecrawl/compare/v5.16.0...v5.16.1) (2026-12-25)


### Fixed

* **doctor:** say nothing of the board's colours where Obsidian keeps no settings ([f628685](https://github.com/sgarciagallego/rolecrawl/commit/f628685b92758f9e20d53303624d279f78c8081a)), refs [#442](https://github.com/sgarciagallego/rolecrawl/issues/442)
* **why:** answer in seconds on a small server ([f628685](https://github.com/sgarciagallego/rolecrawl/commit/f628685b92758f9e20d53303624d279f78c8081a)), refs [#443](https://github.com/sgarciagallego/rolecrawl/issues/443)

## [5.16.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.15.2...v5.16.0) (2026-12-25)


### Added

* **doctor:** try each part of your setup now, and say what puts it right ([dfb8783](https://github.com/sgarciagallego/rolecrawl/commit/dfb8783417507d8053dc5c35a016f3503c956865)), refs [#439](https://github.com/sgarciagallego/rolecrawl/issues/439)
* **why:** say what became of an advert, and which rule or reason left it out ([dfb8783](https://github.com/sgarciagallego/rolecrawl/commit/dfb8783417507d8053dc5c35a016f3503c956865)), refs [#440](https://github.com/sgarciagallego/rolecrawl/issues/440)


### Fixed

* **draft:** say what to mend when a draft stops, in place of "report this as a bug" ([856fb74](https://github.com/sgarciagallego/rolecrawl/commit/856fb74db8a03748ecc39b201d33fb3d5da036f0)), refs [#435](https://github.com/sgarciagallego/rolecrawl/issues/435)
* **init:** name your master CV on the page to check, not "none yet" ([856fb74](https://github.com/sgarciagallego/rolecrawl/commit/856fb74db8a03748ecc39b201d33fb3d5da036f0)), refs [#434](https://github.com/sgarciagallego/rolecrawl/issues/434)
* **init:** offer the board when it is missing, and go back to your name ([856fb74](https://github.com/sgarciagallego/rolecrawl/commit/856fb74db8a03748ecc39b201d33fb3d5da036f0)), refs [#436](https://github.com/sgarciagallego/rolecrawl/issues/436)
* **terminal:** in a container, say what you can type and do on the server ([856fb74](https://github.com/sgarciagallego/rolecrawl/commit/856fb74db8a03748ecc39b201d33fb3d5da036f0)), refs [#432](https://github.com/sgarciagallego/rolecrawl/issues/432)

## [5.15.2](https://github.com/sgarciagallego/rolecrawl/compare/v5.15.1...v5.15.2) (2026-12-25)


### Fixed

* **ai:** say that the AI took too long, not that the connection was lost ([#430](https://github.com/sgarciagallego/rolecrawl/issues/430)) ([402e759](https://github.com/sgarciagallego/rolecrawl/commit/402e759bb39d7dea5c3ffe995914c94265417ce2))

## [5.15.1](https://github.com/sgarciagallego/rolecrawl/compare/v5.15.0...v5.15.1) (2026-12-25)


### Fixed

* **init:** say that a damaged Word CV is damaged, not that Word files cannot be read ([cbbb71a](https://github.com/sgarciagallego/rolecrawl/commit/cbbb71ac48ecdbfd767a211466809b2cc1cbafac)), refs [#422](https://github.com/sgarciagallego/rolecrawl/issues/422)
* **messages:** say "into To draft" where messages said "to To draft" ([cbbb71a](https://github.com/sgarciagallego/rolecrawl/commit/cbbb71ac48ecdbfd767a211466809b2cc1cbafac)), refs [#425](https://github.com/sgarciagallego/rolecrawl/issues/425)

## [5.15.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.14.0...v5.15.0) (2026-12-25)


### Added

* **ai:** choose the AI for reviews, for research and for drafts, and switch with one setting ([d2ed716](https://github.com/sgarciagallego/rolecrawl/commit/d2ed716ab90bd80c578055754db0afe7844f93da)), refs [#387](https://github.com/sgarciagallego/rolecrawl/issues/387)
* **ai:** let ChatGPT do the work on your plan, through Codex ([d2ed716](https://github.com/sgarciagallego/rolecrawl/commit/d2ed716ab90bd80c578055754db0afe7844f93da)), refs [#391](https://github.com/sgarciagallego/rolecrawl/issues/391)
* **ai:** let Gemini review adverts and draft letters, with a key you pay by use ([d2ed716](https://github.com/sgarciagallego/rolecrawl/commit/d2ed716ab90bd80c578055754db0afe7844f93da)), refs [#390](https://github.com/sgarciagallego/rolecrawl/issues/390)
* **ai:** let OpenAI do the work, with a key you pay by use ([d2ed716](https://github.com/sgarciagallego/rolecrawl/commit/d2ed716ab90bd80c578055754db0afe7844f93da)), refs [#389](https://github.com/sgarciagallego/rolecrawl/issues/389)
* **ai:** use Grok, DeepSeek, Mistral, OpenRouter, or a model on your own computer ([d2ed716](https://github.com/sgarciagallego/rolecrawl/commit/d2ed716ab90bd80c578055754db0afe7844f93da)), refs [#392](https://github.com/sgarciagallego/rolecrawl/issues/392)
* **demo:** show what rolecrawl does in one command, with nothing to set up ([a203299](https://github.com/sgarciagallego/rolecrawl/commit/a2032991c4b3c49d1b0212888d2a2e22a2682fef)), refs [#384](https://github.com/sgarciagallego/rolecrawl/issues/384)
* **draft:** give your CV and letters a theme, your colour, your font and a logo from config.toml ([a203299](https://github.com/sgarciagallego/rolecrawl/commit/a2032991c4b3c49d1b0212888d2a2e22a2682fef)), refs [#383](https://github.com/sgarciagallego/rolecrawl/issues/383)
* **init:** set up in six questions, starting from your CV ([fe88daa](https://github.com/sgarciagallego/rolecrawl/commit/fe88daa518c8ccd45558cb577f8c5aa59fbbfed4)), refs [#398](https://github.com/sgarciagallego/rolecrawl/issues/398)
* **init:** start your evidence from the CV you already have ([fe88daa](https://github.com/sgarciagallego/rolecrawl/commit/fe88daa518c8ccd45558cb577f8c5aa59fbbfed4)), refs [#401](https://github.com/sgarciagallego/rolecrawl/issues/401)
* **notify:** tell your phone when a run adds roles and when a draft is ready ([fbd6c70](https://github.com/sgarciagallego/rolecrawl/commit/fbd6c7033be24417fbbc1c1f32b684537a0a9c4f)), refs [#394](https://github.com/sgarciagallego/rolecrawl/issues/394)
* **preview:** see your CV and a sample letter in the look you set, before you have anything drafted ([fe88daa](https://github.com/sgarciagallego/rolecrawl/commit/fe88daa518c8ccd45558cb577f8c5aa59fbbfed4)), refs [#399](https://github.com/sgarciagallego/rolecrawl/issues/399)
* **status:** say what needs you, and how the runs and the watcher are ([4f00d7b](https://github.com/sgarciagallego/rolecrawl/commit/4f00d7b45053752ba87062854e380d920f760b30)), refs [#403](https://github.com/sgarciagallego/rolecrawl/issues/403)


### Fixed

* **ai:** say "the AI" in messages, notes and settings, not Claude, whichever one you chose ([4f00d7b](https://github.com/sgarciagallego/rolecrawl/commit/4f00d7b45053752ba87062854e380d920f760b30)), refs [#406](https://github.com/sgarciagallego/rolecrawl/issues/406)
* **cli:** answer commands people guess, such as update, logs and stop, in place of the full help ([#346](https://github.com/sgarciagallego/rolecrawl/issues/346)) ([554490a](https://github.com/sgarciagallego/rolecrawl/commit/554490a3e303e6b637cc31ce3ea229ba9ea7aa90))
* **cli:** group the commands in --help by when you need them, and say "your rules" for the gate ([#356](https://github.com/sgarciagallego/rolecrawl/issues/356)) ([8358466](https://github.com/sgarciagallego/rolecrawl/commit/835846637756c94ab227aac454d8c3a7eaf1d60c))
* **cli:** link every --help to a new page, Fixing problems, ordered by what you see ([4f00d7b](https://github.com/sgarciagallego/rolecrawl/commit/4f00d7b45053752ba87062854e380d920f760b30)), refs [#405](https://github.com/sgarciagallego/rolecrawl/issues/405)
* **cli:** say which Python is needed, in place of a traceback ([#374](https://github.com/sgarciagallego/rolecrawl/issues/374)) ([27584d0](https://github.com/sgarciagallego/rolecrawl/commit/27584d0fd6e20b69e78edabdca450e02fa7a5bce))
* **collect:** say that your network is down, not that every job board was read ([#360](https://github.com/sgarciagallego/rolecrawl/issues/360)) ([f0d5218](https://github.com/sgarciagallego/rolecrawl/commit/f0d5218863beabc378929f5cb4a64231eeecea3e))
* **draft:** put your name in a PDF's properties in place of a headless browser's ([fe88daa](https://github.com/sgarciagallego/rolecrawl/commit/fe88daa518c8ccd45558cb577f8c5aa59fbbfed4)), refs [#400](https://github.com/sgarciagallego/rolecrawl/issues/400)
* **draft:** say when a program would read your CV wrongly ([#372](https://github.com/sgarciagallego/rolecrawl/issues/372)) ([5b5021f](https://github.com/sgarciagallego/rolecrawl/commit/5b5021f93efe399f4b66c763449e7d516dea238f))
* **draft:** say which fonts, images and styles of your master CV did not load ([#368](https://github.com/sgarciagallego/rolecrawl/issues/368)) ([77549f4](https://github.com/sgarciagallego/rolecrawl/commit/77549f414042e9486dd8705d2c413ae21a6ad7b7))
* **draft:** set a CV or letter that runs a few lines over tighter, before writing it again ([#370](https://github.com/sgarciagallego/rolecrawl/issues/370)) ([2253c5c](https://github.com/sgarciagallego/rolecrawl/commit/2253c5cb6019c0449f205d00bc58486cb8c747be))
* **gate:** keep a job whose advert has a pay or privacy notice for people in one place ([#358](https://github.com/sgarciagallego/rolecrawl/issues/358)) ([eb422ea](https://github.com/sgarciagallego/rolecrawl/commit/eb422eaf14315c41af008cbd4f6b9f145bd4faf9))
* **gate:** name every setting and entry that dropped an advert, in the run note and in add ([#352](https://github.com/sgarciagallego/rolecrawl/issues/352)) ([c0fa5c1](https://github.com/sgarciagallego/rolecrawl/commit/c0fa5c11aa64b346dde3bf903cfdb517a65a2f38))
* **init:** never save an answer that was only partly understood ([0040c26](https://github.com/sgarciagallego/rolecrawl/commit/0040c26aff66acbc146cc4520f18a0c12e7d43bc)), refs [#378](https://github.com/sgarciagallego/rolecrawl/issues/378)
* **init:** read the ordinary ways to write a salary, a time, a country or a folder ([fbd6c70](https://github.com/sgarciagallego/rolecrawl/commit/fbd6c7033be24417fbbc1c1f32b684537a0a9c4f)), refs [#395](https://github.com/sgarciagallego/rolecrawl/issues/395)
* **llm:** check every answer from the AI, ask once more when it does not fit, and never quote it ([d2ed716](https://github.com/sgarciagallego/rolecrawl/commit/d2ed716ab90bd80c578055754db0afe7844f93da)), refs [#388](https://github.com/sgarciagallego/rolecrawl/issues/388)
* **llm:** stop at once when your Claude plan is at its limit or the sign-in no longer works ([#362](https://github.com/sgarciagallego/rolecrawl/issues/362)) ([d625435](https://github.com/sgarciagallego/rolecrawl/commit/d625435b45220dd5b170980409c4211ac939a833))
* **messages:** say what went wrong and what to do next, where a message pointed elsewhere ([0040c26](https://github.com/sgarciagallego/rolecrawl/commit/0040c26aff66acbc146cc4520f18a0c12e7d43bc)), refs [#377](https://github.com/sgarciagallego/rolecrawl/issues/377)
* **notify:** say in each alert what happened and the one thing to do next ([6c04b78](https://github.com/sgarciagallego/rolecrawl/commit/6c04b786d3464a11c30c2235444fbb623349539c)), refs [#409](https://github.com/sgarciagallego/rolecrawl/issues/409)
* **notify:** send one alert for one fault, not two or five ([fbd6c70](https://github.com/sgarciagallego/rolecrawl/commit/fbd6c7033be24417fbbc1c1f32b684537a0a9c4f)), refs [#396](https://github.com/sgarciagallego/rolecrawl/issues/396)
* **preview:** open nothing over SSH, and name the paper you set as yours ([6c04b78](https://github.com/sgarciagallego/rolecrawl/commit/6c04b786d3464a11c30c2235444fbb623349539c)), refs [#412](https://github.com/sgarciagallego/rolecrawl/issues/412)
* **run:** name the adverts that could not be reviewed, and stop when none could be ([#340](https://github.com/sgarciagallego/rolecrawl/issues/340)) ([583938b](https://github.com/sgarciagallego/rolecrawl/commit/583938bcadc17f5552521ab90288945e7993eb12))
* **run:** stop before anything is fetched or written when your vault is not there ([#354](https://github.com/sgarciagallego/rolecrawl/issues/354)) ([e5f7173](https://github.com/sgarciagallego/rolecrawl/commit/e5f717300e9fa7b24229b4499923ace11e403582))
* **schedule:** schedule only a copy that stays, from a folder with any name ([0040c26](https://github.com/sgarciagallego/rolecrawl/commit/0040c26aff66acbc146cc4520f18a0c12e7d43bc)), refs [#379](https://github.com/sgarciagallego/rolecrawl/issues/379) [#322](https://github.com/sgarciagallego/rolecrawl/issues/322)
* **terminal:** wrap long lines and the command list in a narrow terminal ([#348](https://github.com/sgarciagallego/rolecrawl/issues/348)) ([0e0debc](https://github.com/sgarciagallego/rolecrawl/commit/0e0debcc6f565880a469d5a30073990a6a4d5811))
* **tracker:** change a status without dragging; run ./rolecrawl init to get the new views ([#344](https://github.com/sgarciagallego/rolecrawl/issues/344)) ([b153a59](https://github.com/sgarciagallego/rolecrawl/commit/b153a592fda824db5bba9c885a76c273e254236a))
* **watch:** use new settings and keys without a restart, and say when a card is on no column ([0040c26](https://github.com/sgarciagallego/rolecrawl/commit/0040c26aff66acbc146cc4520f18a0c12e7d43bc)), refs [#380](https://github.com/sgarciagallego/rolecrawl/issues/380)

## [5.14.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.13.1...v5.14.0) (2026-12-24)


### Added

* **watch:** put a card you added in the bin once its role is there ([#335](https://github.com/sgarciagallego/rolecrawl/issues/335)) ([e823d41](https://github.com/sgarciagallego/rolecrawl/commit/e823d415e76bbb5654293ed1e8d7dee26ab92ef8))


### Fixed

* **collect:** take the title of a pasted advert without its heading marks ([#333](https://github.com/sgarciagallego/rolecrawl/issues/333)) ([95b21cd](https://github.com/sgarciagallego/rolecrawl/commit/95b21cd76f6d5b71495174438a9034c05bd3ed3b))
* **draft:** accept your own reason for applying, and your right to work in other words ([#330](https://github.com/sgarciagallego/rolecrawl/issues/330)) ([db856a3](https://github.com/sgarciagallego/rolecrawl/commit/db856a373e0546f779b2fefc97ef8d2519174b22))

## [5.13.1](https://github.com/sgarciagallego/rolecrawl/compare/v5.13.0...v5.13.1) (2026-12-24)


### Fixed

* **collect:** read a Workable advert that its job board lists once for each place ([#327](https://github.com/sgarciagallego/rolecrawl/issues/327)) ([31e2e2e](https://github.com/sgarciagallego/rolecrawl/commit/31e2e2e08ce528cb9688af1df6c82d81e07d6649))

## [5.13.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.12.1...v5.13.0) (2026-12-24)


### Added

* **notify:** show rolecrawl's mark on desktop alerts and the README ([#321](https://github.com/sgarciagallego/rolecrawl/issues/321)) ([c88cf62](https://github.com/sgarciagallego/rolecrawl/commit/c88cf62875c2239f6da072352b2a8fae0dc2dc35))


### Fixed

* **watch:** keep watching the board on a full disk, and keep what waits for a role you rename ([#325](https://github.com/sgarciagallego/rolecrawl/issues/325)) ([3dad232](https://github.com/sgarciagallego/rolecrawl/commit/3dad2323f4d046cf492fea55f06583a95f6f153e))

## [5.12.1](https://github.com/sgarciagallego/rolecrawl/compare/v5.12.0...v5.12.1) (2026-12-24)


### Fixed

* **watch:** act on a card moved on a device that does not sync .obsidian ([#318](https://github.com/sgarciagallego/rolecrawl/issues/318)) ([59f3118](https://github.com/sgarciagallego/rolecrawl/commit/59f31183147319c899bb117f0022c11b62117982))

## [5.12.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.11.0...v5.12.0) (2026-12-24)


### Added

* **tracker:** call why you turned a job down its dealbreaker, and drop properties nobody uses ([#313](https://github.com/sgarciagallego/rolecrawl/issues/313)) ([cc9338c](https://github.com/sgarciagallego/rolecrawl/commit/cc9338c0398790692b9e6aa8c2d7f5fd4dfd97aa))

## [5.11.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.10.0...v5.11.0) (2026-12-24)


### Added

* **watch:** fill in the day you applied when you move a card to Applied ([#310](https://github.com/sgarciagallego/rolecrawl/issues/310)) ([100b727](https://github.com/sgarciagallego/rolecrawl/commit/100b7275aa98a0ca06d70dabdd8fb875d3e331fd))

## [5.10.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.9.1...v5.10.0) (2026-12-24)


### Added

* **watch:** undo the work of a move when you drag its card back ([#307](https://github.com/sgarciagallego/rolecrawl/issues/307)) ([460cd7d](https://github.com/sgarciagallego/rolecrawl/commit/460cd7d61a30464816e39f23538b0d3ea294beb2))

## [5.9.1](https://github.com/sgarciagallego/rolecrawl/compare/v5.9.0...v5.9.1) (2026-12-23)


### Fixed

* **claims:** warn when a tool gets your whole career's years, and read "1.000" as German does ([#305](https://github.com/sgarciagallego/rolecrawl/issues/305)) ([e72f4c4](https://github.com/sgarciagallego/rolecrawl/commit/e72f4c4f8900c12445e9cfa3eba284f06bfc1a57))
* **draft:** write fewer letters twice for closing with "glad to talk about" ([#302](https://github.com/sgarciagallego/rolecrawl/issues/302)) ([f743f86](https://github.com/sgarciagallego/rolecrawl/commit/f743f8600001d926f92e4c48944a2dc7ca999c00))

## [5.9.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.8.0...v5.9.0) (2026-12-23)


### Added

* **draft:** keep an earlier draft in a bin for 30 days, then delete it for good ([#299](https://github.com/sgarciagallego/rolecrawl/issues/299)) ([c5f6f97](https://github.com/sgarciagallego/rolecrawl/commit/c5f6f9716d9e62f0a8a972b03f63c43e743e6906))

## [5.8.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.7.0...v5.8.0) (2026-12-23)


### Added

* **draft:** make letters argue for you, and never say what you lack ([#296](https://github.com/sgarciagallego/rolecrawl/issues/296)) ([337efac](https://github.com/sgarciagallego/rolecrawl/commit/337efac9d47ad13b029f89ccfa192000642f78e0))

## [5.7.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.6.0...v5.7.0) (2026-12-23)


### Added

* **draft:** make letters read as connected prose, where each sentence leads to the next ([#293](https://github.com/sgarciagallego/rolecrawl/issues/293)) ([42cee4f](https://github.com/sgarciagallego/rolecrawl/commit/42cee4f6c95f5df7fe0a347d7628727fb80312a3))

## [5.6.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.5.0...v5.6.0) (2026-12-23)


### Added

* **tracker:** ask why you want a job, and show less on the card and in role notes ([#290](https://github.com/sgarciagallego/rolecrawl/issues/290)) ([a899823](https://github.com/sgarciagallego/rolecrawl/commit/a8998232c1e7ba7de38f02de1c97b2a22120abee))

## [5.5.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.4.2...v5.5.0) (2026-12-23)


### Added

* **draft:** keep your CV's summary short, and give a short career one page ([#287](https://github.com/sgarciagallego/rolecrawl/issues/287)) ([d7f265d](https://github.com/sgarciagallego/rolecrawl/commit/d7f265d9dd3a9524e1543a5c8d1d6661a00301ef))

## [5.4.2](https://github.com/sgarciagallego/rolecrawl/compare/v5.4.1...v5.4.2) (2026-12-23)


### Fixed

* **draft:** keep letters and CVs to the limits your evidence gives ([#284](https://github.com/sgarciagallego/rolecrawl/issues/284)) ([ab069f6](https://github.com/sgarciagallego/rolecrawl/commit/ab069f668676fce3dd2ac60a1f9773a7c3f61491))

## [5.4.1](https://github.com/sgarciagallego/rolecrawl/compare/v5.4.0...v5.4.1) (2026-12-23)


### Fixed

* **gate:** keep a remote advert whose own text says people in your country can apply ([#281](https://github.com/sgarciagallego/rolecrawl/issues/281)) ([7d8ebc6](https://github.com/sgarciagallego/rolecrawl/commit/7d8ebc665cca6db44b12c7d739ea00fbf4317ae5))

## [5.4.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.3.2...v5.4.0) (2026-12-23)


### Added

* **draft:** show Claude four example openings when it writes your cover letter ([#277](https://github.com/sgarciagallego/rolecrawl/issues/277)) ([2796bbb](https://github.com/sgarciagallego/rolecrawl/commit/2796bbba4318e433cde1d24e4bf62a89a2916b6a))

## [5.3.2](https://github.com/sgarciagallego/rolecrawl/compare/v5.3.1...v5.3.2) (2026-12-23)


### Fixed

* **draft:** give your whole experience in a letter, not only how long your last job lasted ([#274](https://github.com/sgarciagallego/rolecrawl/issues/274)) ([e394078](https://github.com/sgarciagallego/rolecrawl/commit/e39407835267431807579867080a9f902092ecd4))

## [5.3.1](https://github.com/sgarciagallego/rolecrawl/compare/v5.3.0...v5.3.1) (2026-12-23)


### Fixed

* **tracker:** make every pill on the board easy to read; run ./rolecrawl init to get the colours ([#266](https://github.com/sgarciagallego/rolecrawl/issues/266)) ([0b5c507](https://github.com/sgarciagallego/rolecrawl/commit/0b5c5071084a2e32f41eaeea2218f7273acae261))
* **ui:** keep the links, paths and commands in messages in one piece, so you can copy them ([#271](https://github.com/sgarciagallego/rolecrawl/issues/271)) ([dd5654c](https://github.com/sgarciagallego/rolecrawl/commit/dd5654c0a56e642a2b79b2b85b96d57d3fd20335))

## [5.3.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.2.1...v5.3.0) (2026-12-23)


### Added

* **cli:** type an option with one letter, such as -n for --dry-run ([#260](https://github.com/sgarciagallego/rolecrawl/issues/260)) ([12df42c](https://github.com/sgarciagallego/rolecrawl/commit/12df42cfe21fdeda5357dca24fbea171f9fde15c))


### Fixed

* **run:** report no failed run when a preview typed as --dry stops ([12df42c](https://github.com/sgarciagallego/rolecrawl/commit/12df42cfe21fdeda5357dca24fbea171f9fde15c))

## [5.2.1](https://github.com/sgarciagallego/rolecrawl/compare/v5.2.0...v5.2.1) (2026-12-23)


### Fixed

* **schedule:** say that scheduled runs are paused when the watcher starts none ([#258](https://github.com/sgarciagallego/rolecrawl/issues/258)) ([642619c](https://github.com/sgarciagallego/rolecrawl/commit/642619c9faf0b1cef73d34fa9b9c999459354805))

## [5.2.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.1.2...v5.2.0) (2026-12-23)


### Added

* **claims:** check 79 more tools against your evidence ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))
* **collect:** read back-end, full-stack and DevOps remote jobs too ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))
* **gate:** choose which kinds of employment you would take ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))
* **prompts:** draft and research with examples from no one field ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))
* **review:** name each kind of employment in a role's note ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))
* suit setup, searches, employment and prompts to every software job ([#223](https://github.com/sgarciagallego/rolecrawl/issues/223)) ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))


### Fixed

* **add:** say what to paste and how to end it when add waits for you ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **add:** say when a link is too long to read, and how to shorten it ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **calibrate:** carry on when a day's file of verdicts is damaged ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **calibrate:** count only gaps that any software job can have ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))
* **check:** fail a CV or letter with a placeholder left unfilled ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **check:** only warn when a question may be about location ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **check:** stop a prose check that hangs after 60 seconds ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **claims:** check a sentence that holds a link or an email address ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **claims:** count the evidence that stands after Known gaps ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **claims:** never take a greeting or an employer's name for a tool ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))
* **cli:** name a folder that cannot be written to ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **cli:** take no option from what follows "--" on the command line ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **collect:** follow robots.txt as RFC 9309 says ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **collect:** keep a run going when one advert cannot be read ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **collect:** keep one hostile advert from holding up a run for hours ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **collect:** keep the job feeds for the runs, not the collect command ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **collect:** name every job feed that gives no answer ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **collect:** never read Glassdoor, Indeed or LinkedIn in any country ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **collect:** report a careers page that links to a closed site ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **collect:** stop waiting for a site that answers a little at a time ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **collect:** wait as long as a site that is too busy asks for ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **direct:** keep Himalayas' own link as the one to apply with ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **draft:** put the card back when a draft is stopped ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **draft:** write the letter in the language your locale names ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **fetch:** follow robots.txt and the pace of where a redirect leads ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **gate:** count The Hague, Den Haag and 's-Gravenhage as one town ([6f1ad21](https://github.com/sgarciagallego/rolecrawl/commit/6f1ad218f2e7fe2b602dd72714cbe7aff4563ea1))
* **gate:** drop an advert for its employment only when it is sure ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))
* **gate:** find the words of a job title in any order ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **gate:** keep a fixed-term role for someone who takes contracts ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **gate:** keep a remote advert whose town rolecrawl does not know ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **gate:** keep a remote role in a state or town of your own country ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **gate:** keep an advert when the same role elsewhere is dropped ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **gate:** leave "must be based in" a nearby country to the review ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **image:** name every licence in the images and the package ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **image:** publish ARM images that start on an ARM server ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **image:** run the server's container with fewer rights ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **init:** ask again when an answer cannot be read ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **init:** convert settings with only one of a pair of folder names ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))
* **init:** give examples from more than one field in a setup question ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **init:** hide your alert addresses in the list of what is set ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **init:** keep your answers when you stop setup ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **init:** keep your own notes safe while their links are corrected ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **init:** make a new settings folder readable only by you ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **init:** never invent searches or strengths for an old settings file ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))
* **init:** offer defaults and examples that suit any software job ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* keep adverts you could take, follow each site's rules, and say when a command fails ([#248](https://github.com/sgarciagallego/rolecrawl/issues/248)) ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* keep what you wrote and paid for when a run stops, and drop an advert only when sure ([#253](https://github.com/sgarciagallego/rolecrawl/issues/253)) ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* make messages, help and comments say what the code does ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* name the note that another program saved in another encoding ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* never start a program from the current folder on Windows ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **notify:** name a malformed alert address instead of crashing ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **package:** make every link in the description on PyPI open ([#243](https://github.com/sgarciagallego/rolecrawl/issues/243)) ([0f6ebac](https://github.com/sgarciagallego/rolecrawl/commit/0f6ebacf63479f8926fef95f3370f4032c8fcf33))
* **pay:** name the source of the exchange rates and refresh them ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **pay:** read a plain dollar sign as the currency the advert means ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **pay:** read a sum in the text as pay only when words say it is ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **pay:** read Dutch pay by the hour, day, month and year ([6f1ad21](https://github.com/sgarciagallego/rolecrawl/commit/6f1ad218f2e7fe2b602dd72714cbe7aff4563ea1))
* **pay:** read lakh, European forms and your own dollar ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **pay:** show a day or hour rate instead of saying there is no pay ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **pay:** take the market rate from the job title alone ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **publish:** keep unseen characters out of file names ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **publish:** leave "%%" out of new folder and file names ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **publish:** name dropped places that rolecrawl does not know ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **publish:** name each job feed that is down once, with a count ([50a6efa](https://github.com/sgarciagallego/rolecrawl/commit/50a6efa3ff594bab84590c52300c75f69694daca))
* read sites, check drafts and name things as the documentation says ([#232](https://github.com/sgarciagallego/rolecrawl/issues/232)) ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **review:** never leave a role out for US working hours alone ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **run:** give each run a note of its own, so your words in one stay ([#256](https://github.com/sgarciagallego/rolecrawl/issues/256)) ([6f1ad21](https://github.com/sgarciagallego/rolecrawl/commit/6f1ad218f2e7fe2b602dd72714cbe7aff4563ea1))
* **run:** keep the reviews paid for when Claude's limit is reached ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **run:** refuse a --limit under 1, and name a fault in a --from file ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **run:** say how many finished reviews Ctrl+C loses ([6f1ad21](https://github.com/sgarciagallego/rolecrawl/commit/6f1ad218f2e7fe2b602dd72714cbe7aff4563ea1))
* **run:** tell you that a run stopped even when the disk is full ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* say advert everywhere the help and messages said listing ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* say what happened when the disk is full or research cannot run ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **schedule:** say when a schedule step was refused, and exit with 1 ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **schedule:** show what really starts the runs, cron included ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **settings:** leave documents_dir unset in the settings template ([6f1ad21](https://github.com/sgarciagallego/rolecrawl/commit/6f1ad218f2e7fe2b602dd72714cbe7aff4563ea1))
* **settings:** never fetch a watchlist page on a site never read ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **tracker:** give an advert, its link and closing date one label each ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **ui:** print normally on a terminal that reports no width ([3ac2214](https://github.com/sgarciagallego/rolecrawl/commit/3ac221409977a9b61010fc7569a3a9efb3a1fdd2))
* **watch:** pay at most twice for a draft that is cut off ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **watch:** read a robots.txt again after a day ([98e99e7](https://github.com/sgarciagallego/rolecrawl/commit/98e99e7d4431abb3f184aaeecdc751400e0561db))
* **watch:** run one watcher at a time on a computer ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **watch:** start a run again that was cut off with the watcher ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))
* **watch:** start on time after a clock that was ahead is put right ([a8e12ad](https://github.com/sgarciagallego/rolecrawl/commit/a8e12adffe3abea969231c55d98f7cdd456b9603))

## [5.1.2](https://github.com/sgarciagallego/rolecrawl/compare/v5.1.1...v5.1.2) (2026-12-22)


### Fixed

* **render:** print drafts from a list of what is allowed, and fill in only the values you ask for ([#218](https://github.com/sgarciagallego/rolecrawl/issues/218)) ([6aa7902](https://github.com/sgarciagallego/rolecrawl/commit/6aa79028aef0289149c9f8bd9316f98dc9ecb9ca))

## [5.1.1](https://github.com/sgarciagallego/rolecrawl/compare/v5.1.0...v5.1.1) (2026-12-22)


### Fixed

* keep your name out of web research, and your own words in a role's notes ([#215](https://github.com/sgarciagallego/rolecrawl/issues/215)) ([a1537a7](https://github.com/sgarciagallego/rolecrawl/commit/a1537a781c64bd422af4cf0e475db4823d7dd134))
* **watch:** never pay twice to review a card that could not be saved ([a1537a7](https://github.com/sgarciagallego/rolecrawl/commit/a1537a781c64bd422af4cf0e475db4823d7dd134))

## [5.1.0](https://github.com/sgarciagallego/rolecrawl/compare/v5.0.1...v5.1.0) (2026-12-22)


### Added

* **tracker:** name the board Tracker, write no calibration note, and drop the title headings ([#211](https://github.com/sgarciagallego/rolecrawl/issues/211)) ([ab2094d](https://github.com/sgarciagallego/rolecrawl/commit/ab2094d7850a4fc7467bc987b208e721a389bba9))


### Fixed

* **add:** say when a link leads to a private or local address, instead of blaming robots.txt ([#207](https://github.com/sgarciagallego/rolecrawl/issues/207)) ([cbb5215](https://github.com/sgarciagallego/rolecrawl/commit/cbb5215e09142833c1b1f1adb54bdf7932abba32))
* **check:** check every version number and decimal against your evidence ([#212](https://github.com/sgarciagallego/rolecrawl/issues/212)) ([369dd99](https://github.com/sgarciagallego/rolecrawl/commit/369dd99edc4eb71fd20c7516ae4f983af219bda5))

## [5.0.1](https://github.com/sgarciagallego/rolecrawl/compare/v5.0.0...v5.0.1) (2026-12-22)


### Fixed

* **image:** find new companies on a server, and stop a Python error at every start ([#204](https://github.com/sgarciagallego/rolecrawl/issues/204)) ([da60d5f](https://github.com/sgarciagallego/rolecrawl/commit/da60d5fff7f15d3d1b7510b93319a9b2e723b6fb))

## [5.0.0](https://github.com/sgarciagallego/rolecrawl/compare/v4.4.0...v5.0.0) (2026-12-22)


### ⚠ BREAKING CHANGES

* **llm:** on claude_backend = "claude-code", rolecrawl no longer passes ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN to Claude Code, wherever they were set. If you used that backend on an API key with no Claude login, runs that worked now stop with "Claude is signed out". To keep using the key, follow "Switch Claude backend" in docs/operations.md: install the anthropic package, run rolecrawl with that Python, set claude_backend = "api", then run rolecrawl schedule. To use your plan instead, run claude once and sign in. The api backend is supported against Anthropic's API; with a gateway token it is untested.
* **tracker:** the status Generate is now To draft. Stop the services with rolecrawl schedule --off before updating. Then run rolecrawl init: it backs up the Roles folder and the tracker's views, asks, renames each card at Generate to To draft and writes the views again. Then run rolecrawl schedule. Until init has run, other commands stop and the watcher waits. After that, a card that a device which has not synced sets to Generate is renamed and drafted once by the watcher, and nothing stops.
* **cli:** rolecrawl claims is removed. Type rolecrawl check --claims "<Company>" instead, in scripts too: it prints the same and exits with the same code.
* **cli:** progress, confirmations, headings and hints that were on stdout are on stderr, including init's questions, tracker's, restore's and export --output's confirmations, schedule's "Runs ..." line and run --no-review's line above its table. export --output prints the file's path on stdout. A script that reads rolecrawl's messages from stdout must add 2>&1. A run whose stderr is a terminal no longer writes Status.md or sends alerts when it stops, even with stdin redirected. Nothing moves: there is nothing to run, init included.

### Added

* **cli:** read the API key file and keep log files without systemd ([#138](https://github.com/sgarciagallego/rolecrawl/issues/138)) ([76a3419](https://github.com/sgarciagallego/rolecrawl/commit/76a3419865bf1d2bb386cce18df0a39f16633afa))
* **cli:** remove the claims command, replaced by check --claims since 4.4.0 ([#159](https://github.com/sgarciagallego/rolecrawl/issues/159)) ([aa71bbb](https://github.com/sgarciagallego/rolecrawl/commit/aa71bbbc40157cb2f4c39dc7e78dd98cc0aaa147))
* **cli:** send messages to stderr and only each command's result to stdout, as clig.dev asks ([#155](https://github.com/sgarciagallego/rolecrawl/issues/155)) ([f5425e7](https://github.com/sgarciagallego/rolecrawl/commit/f5425e79383dd33d49379ade2b45bc9f596c55b1))
* **export:** write every role to a CSV file for a spreadsheet ([#144](https://github.com/sgarciagallego/rolecrawl/issues/144)) ([bfa7483](https://github.com/sgarciagallego/rolecrawl/commit/bfa7483b6087fb25a911492bf0d2d8ba4fe71a92))
* **files:** keep rolecrawl's files in Windows' standard folders ([#153](https://github.com/sgarciagallego/rolecrawl/issues/153)) ([ea18c87](https://github.com/sgarciagallego/rolecrawl/commit/ea18c87583eae517c4e075f590a32cbb2559a2b6))
* **llm:** find Claude Code on Windows and read its answers as UTF-8 ([#180](https://github.com/sgarciagallego/rolecrawl/issues/180)) ([76f5c62](https://github.com/sgarciagallego/rolecrawl/commit/76f5c62696bf9ed5a94f21b0f32daa05d21f5577))
* **notify:** desktop alerts on macOS ([#186](https://github.com/sgarciagallego/rolecrawl/issues/186)) ([7a23c6b](https://github.com/sgarciagallego/rolecrawl/commit/7a23c6bacfabfa67cf6b0dfedfefabe9c4df4cf5))
* **render:** find a browser and count pages on macOS and Windows ([#178](https://github.com/sgarciagallego/rolecrawl/issues/178)) ([aba758f](https://github.com/sgarciagallego/rolecrawl/commit/aba758f891f2292b62b8ac5400a9ce6f3f316c08))
* **run:** keep a CSV copy of every role after each run ([#148](https://github.com/sgarciagallego/rolecrawl/issues/148)) ([33078cb](https://github.com/sgarciagallego/rolecrawl/commit/33078cb66bfe0467a0ebea7c9fbecbf4bc691640))
* **schedule:** run and watch the board on macOS ([#182](https://github.com/sgarciagallego/rolecrawl/issues/182)) ([cd43695](https://github.com/sgarciagallego/rolecrawl/commit/cd43695f10ba7cea2165704e6b9239de2b4ebc20))
* **schedule:** run and watch the board on Windows ([#184](https://github.com/sgarciagallego/rolecrawl/issues/184)) ([5a6ccb0](https://github.com/sgarciagallego/rolecrawl/commit/5a6ccb08b827a3c0cd98c13f0c6d4378634a6b66))
* **tracker:** rename the Generate column To draft, and have init rename it in your notes ([#163](https://github.com/sgarciagallego/rolecrawl/issues/163)) ([4fb4194](https://github.com/sgarciagallego/rolecrawl/commit/4fb41945d8ef5847e796c45a196041da7574a861))
* **watch:** alert when Windows refuses to archive a card for 2 hours ([#190](https://github.com/sgarciagallego/rolecrawl/issues/190)) ([af38362](https://github.com/sgarciagallego/rolecrawl/commit/af3836240c0213b5829586e8ef28a445254b1f27))
* **watch:** leave notes that are only in the cloud until they are downloaded ([#188](https://github.com/sgarciagallego/rolecrawl/issues/188)) ([f824bfd](https://github.com/sgarciagallego/rolecrawl/commit/f824bfd705d7594347607969b2dacda89dc2dacc))


### Fixed

* **files:** name a clone's command as python rolecrawl on Windows ([#192](https://github.com/sgarciagallego/rolecrawl/issues/192)) ([da5740c](https://github.com/sgarciagallego/rolecrawl/commit/da5740c473dbfadcb354c0009ae3a93d9c2efec6))
* **gate:** call a job site a job board in the location doubt a role's note shows ([#130](https://github.com/sgarciagallego/rolecrawl/issues/130)) ([244926d](https://github.com/sgarciagallego/rolecrawl/commit/244926de5d808a844de25fa0ab90c01632843319))
* **init:** name your own copy of the old research-deep.md prompt and what replaced it ([#132](https://github.com/sgarciagallego/rolecrawl/issues/132)) ([5e30d00](https://github.com/sgarciagallego/rolecrawl/commit/5e30d00ab9a71ae06ef9ea4b5c065d8fe5baa3fc))
* **llm:** never give Claude Code an API key, so its calls use your plan ([#200](https://github.com/sgarciagallego/rolecrawl/issues/200)) ([dd3a903](https://github.com/sgarciagallego/rolecrawl/commit/dd3a903e14b4af2cf452c6d2f37f0f2d6c52bfaa))
* **llm:** stop your own Claude Code setup reaching rolecrawl's calls to Claude ([#111](https://github.com/sgarciagallego/rolecrawl/issues/111)) ([1707b45](https://github.com/sgarciagallego/rolecrawl/commit/1707b45f3c6934d0cb3d2480d64502a6bf71d6fc))
* **review:** keep a role whose advert only says Remote, marked to check ([1707b45](https://github.com/sgarciagallego/rolecrawl/commit/1707b45f3c6934d0cb3d2480d64502a6bf71d6fc))
* **ui:** show colour, prompts and names correctly on the Windows console ([#122](https://github.com/sgarciagallego/rolecrawl/issues/122)) ([433ffc2](https://github.com/sgarciagallego/rolecrawl/commit/433ffc224923d83e88271753cfbd5af65228b360))

## [4.4.0](https://github.com/sgarciagallego/rolecrawl/compare/v4.3.6...v4.4.0) (2026-12-22)


### Added

* **add:** add an advert you found yourself with rolecrawl add &lt;url&gt; ([#87](https://github.com/sgarciagallego/rolecrawl/issues/87)) ([8667d13](https://github.com/sgarciagallego/rolecrawl/commit/8667d13bab6d282a6727dcff6789f5fdf2201dfd))
* **check:** check only an application's claims with rolecrawl check --claims ([#93](https://github.com/sgarciagallego/rolecrawl/issues/93)) ([1094641](https://github.com/sgarciagallego/rolecrawl/commit/1094641e0506118196fa0140b7261303beed3b62))
* **collect:** read one advert from its address ([#85](https://github.com/sgarciagallego/rolecrawl/issues/85)) ([0cb7906](https://github.com/sgarciagallego/rolecrawl/commit/0cb790655d56e040ad0d4470fd7129ddd9308d5a))
* **llm:** stop calls to Claude for the day at max_calls_per_day, on both backends ([#107](https://github.com/sgarciagallego/rolecrawl/issues/107)) ([ff7d505](https://github.com/sgarciagallego/rolecrawl/commit/ff7d50555c42b8f724f6f1291c391922ea479b7d))
* **watch:** add an advert from the board, with the plus on a new To add column ([#89](https://github.com/sgarciagallego/rolecrawl/issues/89)) ([afe58f3](https://github.com/sgarciagallego/rolecrawl/commit/afe58f3bb1c6a3346c1658e16921a7d2ac1fd948))


### Fixed

* **collect:** skip a job board whose name could point its address at another site ([#97](https://github.com/sgarciagallego/rolecrawl/issues/97)) ([2efc767](https://github.com/sgarciagallego/rolecrawl/commit/2efc767cd30e2754622c6e49b78f2b0e263a6d22))
* **common:** fetch only public addresses, over http or https ([#83](https://github.com/sgarciagallego/rolecrawl/issues/83)) ([57c4277](https://github.com/sgarciagallego/rolecrawl/commit/57c42779ad9950c60154de5b0f0858b095def6fd))
* **common:** one lock for the files a run and the watcher both save ([#80](https://github.com/sgarciagallego/rolecrawl/issues/80)) ([2fbadc5](https://github.com/sgarciagallego/rolecrawl/commit/2fbadc5379db215156c0b748fe914c55b01ee724))
* **draft:** keep company research in a block of its own when drafting a letter ([#101](https://github.com/sgarciagallego/rolecrawl/issues/101)) ([3e4fb05](https://github.com/sgarciagallego/rolecrawl/commit/3e4fb05d597a97e0127eba0bf75e999a8a9c24ec))
* **draft:** make every file name built from outside text safe on every system ([#118](https://github.com/sgarciagallego/rolecrawl/issues/118)) ([0827018](https://github.com/sgarciagallego/rolecrawl/commit/0827018bb76be4948ed07dc0386441ac60a8df56))
* **render:** print PDFs on a system without os.geteuid ([#115](https://github.com/sgarciagallego/rolecrawl/issues/115)) ([f344765](https://github.com/sgarciagallego/rolecrawl/commit/f3447650f9e93e950e461233649d14e6327df91b))
* **research:** keep your evidence out of the research that reads the web ([#109](https://github.com/sgarciagallego/rolecrawl/issues/109)) ([56d8516](https://github.com/sgarciagallego/rolecrawl/commit/56d85166469c1e12fbb995ddd064aa9d6e7c8cf3))
* **roles:** show images, HTML and plugin code from an advert or Claude as text in notes ([#99](https://github.com/sgarciagallego/rolecrawl/issues/99)) ([23ea863](https://github.com/sgarciagallego/rolecrawl/commit/23ea8631f0cc6b04c18d3d240a18c36df0907552))
* **roles:** wait for a file another program holds before moving a role ([#120](https://github.com/sgarciagallego/rolecrawl/issues/120)) ([9f945aa](https://github.com/sgarciagallego/rolecrawl/commit/9f945aa52afcf28f12d4815d2476eabe508dc633))
* **verify_claims:** stop a draft claiming the advert's numbers as yours ([#105](https://github.com/sgarciagallego/rolecrawl/issues/105)) ([4664874](https://github.com/sgarciagallego/rolecrawl/commit/466487437c308c3482ca17c374f39296fcba06e9))

## [4.3.6](https://github.com/sgarciagallego/rolecrawl/compare/v4.3.5...v4.3.6) (2026-12-21)


### Fixed

* **collect:** read Lever pay ranges and feed dates, and leave missing parts out of listings ([#72](https://github.com/sgarciagallego/rolecrawl/issues/72)) ([daab730](https://github.com/sgarciagallego/rolecrawl/commit/daab7302a3df4833173692119eec8c332d57dfda))
* never look for new companies on a --no-review preview, and tidy migrated notes ([#74](https://github.com/sgarciagallego/rolecrawl/issues/74)) ([a645dff](https://github.com/sgarciagallego/rolecrawl/commit/a645dff415779ef07b8d127ade1d708ff277426e))
* read your settings when a command first needs them, not when it loads ([#67](https://github.com/sgarciagallego/rolecrawl/issues/67)) ([8fdffb8](https://github.com/sgarciagallego/rolecrawl/commit/8fdffb8b7b52fced0a969b4c8d152aafba4be0d0))

## [4.3.5](https://github.com/sgarciagallego/rolecrawl/compare/v4.3.4...v4.3.5) (2026-12-21)


### Fixed

* draft alerts, coverage retries and logs that keep your settings private ([#56](https://github.com/sgarciagallego/rolecrawl/issues/56)) ([72a9128](https://github.com/sgarciagallego/rolecrawl/commit/72a91281ae2a3f03d9fc4692352c45a1a1d727e2))
* handle a role archived mid-research, an offline run, and a leftover data file ([#54](https://github.com/sgarciagallego/rolecrawl/issues/54)) ([e66ab4b](https://github.com/sgarciagallego/rolecrawl/commit/e66ab4bf705eb2255b9cda18200dd6715a9d599d))
* **prompts:** mark the advert as data in the review, and write in your locale's language ([#61](https://github.com/sgarciagallego/rolecrawl/issues/61)) ([bc03e7a](https://github.com/sgarciagallego/rolecrawl/commit/bc03e7a2874c350527865d9cdf222fc100563afd))
* **verify_claims:** check small numbers that make a claim, such as 42% or 3x faster ([#52](https://github.com/sgarciagallego/rolecrawl/issues/52)) ([eecab60](https://github.com/sgarciagallego/rolecrawl/commit/eecab60d2da37dfb9f1a28133ef4cbaa183c7fe4))
* word messages plainly and name the command as you type it, rolecrawl or ./rolecrawl ([#63](https://github.com/sgarciagallego/rolecrawl/issues/63)) ([cf94c69](https://github.com/sgarciagallego/rolecrawl/commit/cf94c69fbaf82f119f58a419fc2cace6fa8b78de))

## [4.3.4](https://github.com/sgarciagallego/rolecrawl/compare/v4.3.3...v4.3.4) (2026-12-21)


### Fixed

* **privacy:** keep your letter, CV and settings out of logs, alerts and the golden cases ([#37](https://github.com/sgarciagallego/rolecrawl/issues/37)) ([3c2247b](https://github.com/sgarciagallego/rolecrawl/commit/3c2247b45fd9a6ec2b1c971c54e97041ba1a96f4))
* **research:** read the advert as data, so its text can't give research instructions ([#32](https://github.com/sgarciagallego/rolecrawl/issues/32)) ([6bc90d4](https://github.com/sgarciagallego/rolecrawl/commit/6bc90d44b080e7de42c8c5c756747100f50aa244))
* say what to install or check when a tool or file is missing, instead of a crash report ([#47](https://github.com/sgarciagallego/rolecrawl/issues/47)) ([0282353](https://github.com/sgarciagallego/rolecrawl/commit/0282353d8f9a353b4491ed7bdf2e2574178d4ccd))
* **vault:** keep a card where you moved it while research, draft or restore runs ([#35](https://github.com/sgarciagallego/rolecrawl/issues/35)) ([cb0531e](https://github.com/sgarciagallego/rolecrawl/commit/cb0531eabb286ecfd34015101f55ea6d25e5cf2c))

## [4.3.3](https://github.com/sgarciagallego/rolecrawl/compare/v4.3.2...v4.3.3) (2026-12-21)


### Fixed

* **cli:** name an installed copy rolecrawl, not ./rolecrawl, in its help and messages ([#27](https://github.com/sgarciagallego/rolecrawl/issues/27)) ([889e260](https://github.com/sgarciagallego/rolecrawl/commit/889e2605e6be1ec54c06e6fdee795ad5bc412215))

## [4.3.2](https://github.com/sgarciagallego/rolecrawl/compare/v4.3.1...v4.3.2) (2026-12-21)


### Fixed

* **image:** leave pip and its vendored libraries out of the published image ([#25](https://github.com/sgarciagallego/rolecrawl/issues/25)) ([9931cfe](https://github.com/sgarciagallego/rolecrawl/commit/9931cfe5ecd61497e267f351adb0d95934acfa91))

## [4.3.1](https://github.com/sgarciagallego/rolecrawl/compare/v4.3.0...v4.3.1) (2026-12-21)


### Fixed

* **render:** print drafts as untrusted, and read job boards politely and within their terms ([#21](https://github.com/sgarciagallego/rolecrawl/issues/21)) ([b3b4b46](https://github.com/sgarciagallego/rolecrawl/commit/b3b4b46350476fd771b49a171d2cac92adf4ce2b))

## [4.3.0](https://github.com/sgarciagallego/rolecrawl/compare/v4.2.0...v4.3.0) (2026-12-20)


### Added

* **pay:** estimate market pay for any kind of role, publish the image, and show what's drafting ([1440376](https://github.com/sgarciagallego/rolecrawl/commit/1440376583bce936d6adc3cd4127bc909ac140ec))

## [4.2.0](https://github.com/sgarciagallego/rolecrawl/compare/v4.1.1...v4.2.0) (2026-12-20)


### Added

* **init:** make a new install work end to end, on a desktop or a server ([8f8e7d5](https://github.com/sgarciagallego/rolecrawl/commit/8f8e7d54bef92c775118d7929313962dac665031))

## [4.1.1](https://github.com/sgarciagallego/rolecrawl/compare/v4.1.0...v4.1.1) (2026-12-20)


### Fixed

* **watch:** keep one failure from stalling the board, and say what to do when something stops ([f5f7650](https://github.com/sgarciagallego/rolecrawl/commit/f5f765031403445ba54e7396d0eb240cfaabb94e))

## [4.1.0](https://github.com/sgarciagallego/rolecrawl/compare/v4.0.1...v4.1.0) (2026-12-20)


### Added

* **draft:** serve documents from a server, re-check a draft you edit, and draft from your own notes ([aec3f53](https://github.com/sgarciagallego/rolecrawl/commit/aec3f53d24f3c8bd966170318287aaf8b69747ff))
* **draft:** serve documents from a server, re-check a draft you edit, and draft from your own notes ([ef0a4c9](https://github.com/sgarciagallego/rolecrawl/commit/ef0a4c97a329c67d89944d6daccea347afb508ef))

## [4.0.1](https://github.com/sgarciagallego/rolecrawl/compare/v4.0.0...v4.0.1) (2026-12-20)


### Fixed

* **tracker:** say "None stated" under Due when an advert gives no closing date ([9c2aabd](https://github.com/sgarciagallego/rolecrawl/commit/9c2aabd471f082b936a7c07f5275ebb25af4b303))
* **tracker:** show a pill's value alone, since a card already prints the property's name ([90ced36](https://github.com/sgarciagallego/rolecrawl/commit/90ced3644a5c19b2ba00241d914eb9feee6bdd39))
* **tracker:** show each card field once, and say when there is no closing date ([c6e1845](https://github.com/sgarciagallego/rolecrawl/commit/c6e1845d84ef7a9e47d16a22a76420ddccd4b7ba))

## [4.0.0](https://github.com/sgarciagallego/rolecrawl/compare/v3.0.0...v4.0.0) (2026-12-20)


### ⚠ BREAKING CHANGES

* **tracker:** role notes use new properties (skills, location, values in place of skills_fit, remote, mission) and new note names. Run ./rolecrawl init: it copies the Roles folder to your backups, converts every role and rewrites the tracker. Anything you wrote in an Index is kept under "My notes". Other commands stop until it's done.

### Added

* **deploy:** add a container image and a guide for running on a server ([4ffa1dc](https://github.com/sgarciagallego/rolecrawl/commit/4ffa1dc64c330da18230611944a6f690b9e1dc71))
* **deploy:** add a container image and a guide for running on a server ([101825f](https://github.com/sgarciagallego/rolecrawl/commit/101825f10331bfeb3c186b935acf622279cc15c9))
* **draft:** draft and check applications when you move a card to Generate ([9079c6a](https://github.com/sgarciagallego/rolecrawl/commit/9079c6ad577f2a4781fa0f039c4112c4e28081cc))
* **draft:** draft and check applications when you move a card to Generate ([d69bb86](https://github.com/sgarciagallego/rolecrawl/commit/d69bb86e84f7b412d5ac9614739e76d61bf5dcb0))
* **tracker:** give each role four notes with fixed sections, and a card that shows what you act on ([6d548be](https://github.com/sgarciagallego/rolecrawl/commit/6d548be5bda8115a5cf7a585877c5f3810c5d8ef))


### Fixed

* **gate:** stop roles limited to another country passing as remote ([4f204ee](https://github.com/sgarciagallego/rolecrawl/commit/4f204ee03588d6dd8b1a94dacdf805bef387eff4))
* **gate:** stop roles limited to another country passing as remote ([b43a139](https://github.com/sgarciagallego/rolecrawl/commit/b43a13940f5c6714c5a923e25a1eda63e19197f1))

## [3.0.0](https://github.com/sgarciagallego/rolecrawl/compare/v2.1.1...v3.0.0) (2026-12-20)


### ⚠ BREAKING CHANGES

* the project is renamed rolecrawl. After updating, run ./rolecrawl init once to move your settings, data and schedule from the agentic-job-scout folders. Rename any JOB_SCOUT_CONFIG, JOB_SCOUT_HOME or JOB_PIPELINE_REVIEW you set to ROLECRAWL_CONFIG, ROLECRAWL_HOME or ROLECRAWL_REVIEW.

### Added

* rename the project to rolecrawl ([28dff5b](https://github.com/sgarciagallego/rolecrawl/commit/28dff5b4c767c7af6888b3d59be6f5fbc2372da9))


### Fixed

* **applications:** put the introduction first and keep why-them light in cover letters ([eb394ee](https://github.com/sgarciagallego/rolecrawl/commit/eb394ee1713aebd2a6273229d745e67bc5246269))
* **init:** keep systemctl's output out of setup and stop asking about a schedule it just turned on ([64d98c2](https://github.com/sgarciagallego/rolecrawl/commit/64d98c20007c0b6f2413dd15bfb8d5183bf3ab12))
* **research:** count a match as close only when the company's work and mission match yours ([f90aec2](https://github.com/sgarciagallego/rolecrawl/commit/f90aec2328de242376f8b54b5ef5cfa0d833cddc))
* **research:** let a close match carry more interest in the opening, from your values and interests ([3c7da8f](https://github.com/sgarciagallego/rolecrawl/commit/3c7da8f52b063b1a8eea9418baca016ae653a8ce))
* **research:** never open a letter draft with the applicant's name ([0eb7e98](https://github.com/sgarciagallego/rolecrawl/commit/0eb7e982d4b81ca6d4826a31165a720d40932d2a))
* **schedule:** say when the next run is, not systemctl's timer table ([bb6209b](https://github.com/sgarciagallego/rolecrawl/commit/bb6209b3dd72b8067432efa6db9f217607d82059))

## [2.1.1](https://github.com/sgarciagallego/agentic-job-scout/compare/v2.1.0...v2.1.1) (2026-12-19)


### Fixed

* **init:** save every answer in its setting's place in config.toml, never appended ([32b1c0f](https://github.com/sgarciagallego/agentic-job-scout/commit/32b1c0fea72cea03976f4ecd1809f957794a616d))

## [2.1.0](https://github.com/sgarciagallego/agentic-job-scout/compare/v2.0.1...v2.1.0) (2026-12-19)


### Added

* **cli:** colour, symbols and clearer questions, following clig.dev and NO_COLOR ([7f9d1c3](https://github.com/sgarciagallego/agentic-job-scout/commit/7f9d1c3880ddb64e8fc3abd7de89f3cb1433c97f))
* **init:** show what's already set when setup runs again, and add --version ([34fd7d8](https://github.com/sgarciagallego/agentic-job-scout/commit/34fd7d8010331b260c9bc23cc379f298df65bd54))


### Fixed

* **llm:** mark headless Claude runs so the project's Stop hook skips them ([4b9e479](https://github.com/sgarciagallego/agentic-job-scout/commit/4b9e47989967a6e14f6a4579fff355a760734a16))

## [2.0.1](https://github.com/sgarciagallego/agentic-job-scout/compare/v2.0.0...v2.0.1) (2026-12-19)


### Fixed

* **publish:** match the coverage sentence to its numbers, and close up spaces in folder names ([de988dd](https://github.com/sgarciagallego/agentic-job-scout/commit/de988dd226dd35c8710f36953c0a34c3c3d9b996))

## [2.0.0] - 2026-12-19

Settings move to a commented `config.toml`, your data moves out of the project, and setup asks for everything personal. After updating, run `./scout init`, then `./scout schedule`.

### Breaking changes

- **Settings are in `~/.config/agentic-job-scout/config.toml`, not `config.json` in the project.** Every setting has a comment saying what it does. Run `./scout init` to move your settings across; your old file is kept as `config.json.<date>.bak`. Until then, runs stop and say so.
- **Your data lives in the XDG folders, not the project's `state/` and `runs/`.** Your boards and Claude's verdicts go to `~/.local/share/agentic-job-scout/`, seen adverts, fingerprints and logs to `~/.local/state/agentic-job-scout/`, and listings to `~/.cache/agentic-job-scout/`. `./scout init` shows where each file goes, asks, and moves them without writing over anything. Until then, other commands stop.
- **The scheduled run starts the package, not the `./scout` launcher, and logs to `~/.local/state/agentic-job-scout/logs/pipeline.log`.** Run `./scout schedule` to rewrite the timer's service.
- **Prompts, reference lists, templates and unit files moved into the package, `src/agentic_job_scout/`.** Copies you've made in `~/.config/agentic-job-scout/` keep working: the paths inside that folder are unchanged.

### Added

- `pip install .` and `pipx install .` give a working `job-scout` command; until now it worked only from a clone.
- Setup asks how and where you'd work: remote, hybrid or on-site (pick any), where you live, the places you could reach, and the most office days a week you'd do. The filter and Claude's review follow your answers, and a hybrid advert asking for more office days than your limit is dropped.
- Setup asks, once each, for the rest of what only you can answer: your elevator pitch, values, interests and right to work; skills you don't have and tools close to yours; roles to leave out; claims your CV must never make; and companies to watch.
- The prompts are Markdown files in `prompts/`, and the place, tool and gap-label lists are commented TOML in `data/`. Copy one to the same path under `~/.config/agentic-job-scout/` to change it for yourself; updates never overwrite your copy. See [Customising](docs/customising.md).
- An editor schema, `config.schema.json`, so editors like VS Code (with Even Better TOML) complete and explain each setting.
- Cover letters: an opening drawn from why you want that company, the hiring manager's name when the advert gives it, and a tone matched to the company. `./scout check` fails a letter that asks about location, and warns when a CV leaves out your right to work.
- `AGENTS.md`, with the commands, boundaries and conventions for coding agents.
- CI on GitHub Actions: lint, types and tests on Python 3.12 to 3.15, an installed wheel, and every commit message in a pull request.
- `CONTRIBUTING.md` and `SECURITY.md`.

### Changed

- `data/companies.json` is the same starting list for everyone. Boards your runs find go to your own `companies.json`.
- `Calibration.md` keeps sections you've added by hand, and counts Postgres and PostgreSQL as one gap.
- CVs and letters give LinkedIn and GitHub as full addresses, and the CV states the password for the case studies.
- Commit messages are checked against commitlint's standard rules: lowercase type and scope, no sentence-case summary, no full stop, and lines of at most 100 characters.
- Log lines name their module in full, such as `agentic_job_scout.run`.

## [1.0.0] - 2026-12-18

The first release: discovery across about 35,000 company job boards, collection from job feeds and company boards, a rules filter, Claude's review against your evidence, pay checks, company research, an Obsidian tracker, scheduled runs, and checks on your CV and cover letter.

[2.0.0]: https://github.com/sgarciagallego/agentic-job-scout/compare/v1.0.0...v2.0.0
[1.0.0]: https://github.com/sgarciagallego/agentic-job-scout/releases/tag/v1.0.0
