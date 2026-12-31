# Changelog

## [0.16.0](https://github.com/unified-systems-com/github-core-tap/compare/v0.15.7...v0.16.0) (2026-12-31)


### ⚠ BREAKING CHANGES

* requires tap 0.10 and the 0.10 releases of identity_core, git_core, compliance_core, computing_core and sigstore_core. github_core__collection_scope carries tap_run_id in place of run_id.

### Bug Fixes

* run on tap 0.10 ([190d516](https://github.com/unified-systems-com/github-core-tap/commit/190d516deb078c3a05dd4cf718f67649ec3356ac)), refs [#288](https://github.com/unified-systems-com/github-core-tap/issues/288) [#290](https://github.com/unified-systems-com/github-core-tap/issues/290)

## [0.15.7](https://github.com/unified-systems-com/github-core-tap/compare/v0.15.6...v0.15.7) (2026-12-16)


### Bug Fixes

* accept computing_core 0.16 and compliance_core 0.9.7, on tap v0.8.0 ([e15952c](https://github.com/unified-systems-com/github-core-tap/commit/e15952cfc3082d9da279fa827ce1120e55b74a00))
* accept computing_core 0.16 and compliance_core 0.9.7, on tap v0.8.0 ([910f125](https://github.com/unified-systems-com/github-core-tap/commit/910f125ea1450d148bbd08469231a6cf071cf1d9))
* key an SBOM finding by the package's distribution too ([1a65350](https://github.com/unified-systems-com/github-core-tap/commit/1a653501f29ee879bfd52797200d935c62cd3c11))

## [0.15.6](https://github.com/unified-systems-com/github-core-tap/compare/v0.15.5...v0.15.6) (2026-12-12)


### Bug Fixes

* accept computing_core 0.14 (floor 0.14.2) and boot CI on v0.14.2 ([c8c39ab](https://github.com/unified-systems-com/github-core-tap/commit/c8c39ab82ab3b61b42fae2a18fe8481d6524b52d))
* accept computing_core 0.14 (floor 0.14.2) and boot CI on v0.14.2 ([4b2b377](https://github.com/unified-systems-com/github-core-tap/commit/4b2b377dfa7f2a7c23f21d4c1823de81f754ebd9))

## [0.15.5](https://github.com/unified-systems-com/github-core-tap/compare/v0.15.4...v0.15.5) (2026-12-08)


### Bug Fixes

* call TAP's API at /api/tap_grid/ instead of the /api/v1/ transition ([8dcf561](https://github.com/unified-systems-com/github-core-tap/commit/8dcf561c0b10d57fb5778ed3168385ddd3bb4ada))
* raise the tap floor to v0.7.1 (tap[#1760](https://github.com/unified-systems-com/github-core-tap/issues/1760)); sigstore_core v0.7.0, git_core and identity_core v0.2.1, compliance_core v0.9.3, computing_core v0.13.1 ([7769783](https://github.com/unified-systems-com/github-core-tap/commit/7769783d3d0fa0966f822a4e86db45bdba402119))
* raise the tap floor to v0.7.1 (tap[#1760](https://github.com/unified-systems-com/github-core-tap/issues/1760)); sigstore_core v0.7.0, git_core and identity_core v0.2.1, compliance_core v0.9.3, computing_core v0.13.1 ([98a0f5f](https://github.com/unified-systems-com/github-core-tap/commit/98a0f5fb9fb8658b4dc563ebef02a0a0749d9db9))
* refuse a scratch environment that does not set every variable gh needs ([0f32c7a](https://github.com/unified-systems-com/github-core-tap/commit/0f32c7a3cae739aed98e65a8de76347a5081ff8b))

## [0.15.4](https://github.com/unified-systems-com/github-core-tap/compare/v0.15.3...v0.15.4) (2026-12-07)


### Bug Fixes

* **skills:** create-github-app writes the App private key 0600 from the start ([47f0014](https://github.com/unified-systems-com/github-core-tap/commit/47f0014c135f32252b0ded57cc64525fc6b51989))
* **skills:** create-github-app writes the App private key 0600 from the start ([1b37247](https://github.com/unified-systems-com/github-core-tap/commit/1b37247377dc4fbdc86a9adbd43a1fff50614928))
* **skills:** refuse a symlinked credential envelope before tightening it (PR [#275](https://github.com/unified-systems-com/github-core-tap/issues/275) review) ([a0e0df9](https://github.com/unified-systems-com/github-core-tap/commit/a0e0df9902a3ca3982c16b2d79f26a6802f9073b))
* **skills:** tighten the old envelope through a no-follow descriptor before moving it aside (PR [#275](https://github.com/unified-systems-com/github-core-tap/issues/275) review round 2) ([8b827ed](https://github.com/unified-systems-com/github-core-tap/commit/8b827ed72621a0f74e5cb1d4b8ba8268138ccc3c))

## [0.15.3](https://github.com/unified-systems-com/github-core-tap/compare/v0.15.2...v0.15.3) (2026-12-03)


### Features

* make both collectors configurable and move run settings out of the envelope ([a86fce5](https://github.com/unified-systems-com/github-core-tap/commit/a86fce5a75468cc2fd8e30acb75f3622e82879a2))
* make both collectors configurable and move run settings out of the envelope ([2fad92f](https://github.com/unified-systems-com/github-core-tap/commit/2fad92f123368cb714441b3f42c60a1e349f7296))


### Bug Fixes

* a falsifier refuses a revision whose settings it cannot read, and the test envelope ref is not named like a secret ([3dc8131](https://github.com/unified-systems-com/github-core-tap/commit/3dc8131664d3d2c7b5cf1805acd5c4551e004dd0))
* a github_core configuration may name only a github_core envelope ([0c2802d](https://github.com/unified-systems-com/github-core-tap/commit/0c2802d74d740a6a290c9fdc396ce5e5d740ec4f))

## [0.15.2](https://github.com/unified-systems-com/github-core-tap/compare/v0.15.1...v0.15.2) (2026-12-03)


### Features

* cut over both github_core collectors to the run report (tap[#1447](https://github.com/unified-systems-com/github-core-tap/issues/1447)) ([c9164ad](https://github.com/unified-systems-com/github-core-tap/commit/c9164ad3254bb8ae765914e154afe36dd2b8df89))
* cut over to the run report (tap[#1447](https://github.com/unified-systems-com/github-core-tap/issues/1447)) ([d1f8220](https://github.com/unified-systems-com/github-core-tap/commit/d1f8220d21cecdd2259a3d9152e0a1d500b032fa))
* require core v0.6.4, the run report's release ([4ff089f](https://github.com/unified-systems-com/github-core-tap/commit/4ff089fa23429f02e5571e66749bce53d774bd58))

## [0.15.1](https://github.com/unified-systems-com/github-core-tap/compare/v0.15.0...v0.15.1) (2026-11-29)


### Bug Fixes

* allow computing_core 0.13 ([f443d97](https://github.com/unified-systems-com/github-core-tap/commit/f443d97c70c2fe09b5117498b45759033f1b29ff))
* allow computing_core 0.13 ([768e511](https://github.com/unified-systems-com/github-core-tap/commit/768e5111c5fede2dd3afc180762a5ae0840d4f4a))

## [0.15.0](https://github.com/unified-systems-com/github-core-tap/compare/v0.14.4...v0.15.0) (2026-11-29)


### ⚠ BREAKING CHANGES

* needs TAP >= 0.6.0; a database holding the pre-reset chain must be reloaded. Collectors run against their seeded run configuration, and self_test takes a CollectorConfig.

### Features

* reset to one 0001_baseline at the TAP 0.6.0 floor ([9b73322](https://github.com/unified-systems-com/github-core-tap/commit/9b73322ac1d8302bfa736bd9216116ed085e8122))


### Bug Fixes

* raise the plugin dependency floors to their TAP 0.6.0 reset releases ([46ab27f](https://github.com/unified-systems-com/github-core-tap/commit/46ab27fef099d9695dc45dffd62581588e3351d3))

## [0.14.4](https://github.com/unified-systems-com/github-core-tap/compare/v0.14.3...v0.14.4) (2026-11-25)


### Bug Fixes

* ship the history event-time migration on the tap v0.5.0 floor ([ae06b96](https://github.com/unified-systems-com/github-core-tap/commit/ae06b9621038bb731ca4b02784c46d88864c35bf))
* ship the history event-time migration on the tap v0.5.0 floor ([3b732bb](https://github.com/unified-systems-com/github-core-tap/commit/3b732bb7edae253a0aa4301fc222fe94900de1a6))

## [0.14.3](https://github.com/unified-systems-com/github-core-tap/compare/v0.14.2...v0.14.3) (2026-11-25)


### Bug Fixes

* **grift:** collectors stamp core's format "1" header instead of writing "0" ([39323eb](https://github.com/unified-systems-com/github-core-tap/commit/39323eb52a332dc891e87dc99131b96c276ad162))
* **grift:** collectors stamp core's format "1" header instead of writing "0" ([15bd1cf](https://github.com/unified-systems-com/github-core-tap/commit/15bd1cf491b7fc5b2393c4e401353ebcbe8e2d12))

## [0.14.2](https://github.com/unified-systems-com/github-core-tap/compare/v0.14.1...v0.14.2) (2026-11-24)


### Features

* declare event time for every model (tap v0.4.7) ([deaa804](https://github.com/unified-systems-com/github-core-tap/commit/deaa804d4ee196157e6458e4477170dbab8e9179))
* declare event time for every model (tap v0.4.7) ([3942027](https://github.com/unified-systems-com/github-core-tap/commit/39420275e0bcb09b8b8fb2269e7e43f92fad1afb))

## [0.14.1](https://github.com/unified-systems-com/github-core-tap/compare/v0.14.0...v0.14.1) (2026-11-16)


### Features

* declare Dimension nodes for this plugin's dimension keys ([ceb8c2d](https://github.com/unified-systems-com/github-core-tap/commit/ceb8c2d4d1f6d470767c67da9a4080cb42b67af9))
* declare Dimension nodes for this plugin's dimension keys (github.observation, github.surface) ([28e3801](https://github.com/unified-systems-com/github-core-tap/commit/28e380156f7d3bcd9edddc48e22a5f57ced1bc52))
* declare github.owner and github.repo; run against core main's dimension storage ([24ac396](https://github.com/unified-systems-com/github-core-tap/commit/24ac396d3682311f965f7f1373b7ec5c8cdfee15))
* **sbom:** GROUP NULLS - write an observed CVSS, SSVC, KEV or EPSS group whole, members with no value as None ([#240](https://github.com/unified-systems-com/github-core-tap/issues/240)) ([05d8ac3](https://github.com/unified-systems-com/github-core-tap/commit/05d8ac3d662c78f6509f816c9c8654722ffe17e7))


### Bug Fixes

* **ci-record:** pin git_core v0.1.2 and compliance_core v0.8.12, the releases that carry their Dimension seeds ([a820487](https://github.com/unified-systems-com/github-core-tap/commit/a820487c81f89f665d0d73c3207d43520a2fa68d))
* **collector:** the readiness line reports the scope the run walked [via demo-dev] ([d919afe](https://github.com/unified-systems-com/github-core-tap/commit/d919afed582d2e8d4387ce862a4bdb4b9557d6ff))


### Documentation

* **vocabulary:** backlog audit_log_event, blocked on Enterprise Cloud tier ([a797184](https://github.com/unified-systems-com/github-core-tap/commit/a797184e4b5706849a14c4e9132e252bfe3fc80d))

## [0.12.2](https://github.com/unified-systems-com/tap-plugin-github-core/compare/v0.12.1...v0.12.2) (2026-09-26)


### Bug Fixes

* **ci:** drop the nightly's latest-release row; run vs core main only [via bom-bom] ([b58d6e5](https://github.com/unified-systems-com/tap-plugin-github-core/commit/b58d6e501720ab204732b65f5b09adbb0ff91dc2))
* **ci:** drop the nightly's latest-release row; the nightly runs vs core main only ([3493379](https://github.com/unified-systems-com/tap-plugin-github-core/commit/34933790120b60cf16b118da163deb46fbce244f))
