# Original project

This is a fork of [corna/me_cleaner](https://github.com/corna/me_cleaner), whose
last release is v1.2 (2018). In October 2026 its author [added four
maintainers](https://github.com/corna/me_cleaner/issues/441), so it might
resume. The best result is a single project: before a big change check what is
happening there, and prefer to offer the work back.

## Open pull requests (checked in December 2026)

| PR | Subject | Here |
|----|---------|------|
| [384](https://github.com/corna/me_cleaner/pull/384) | HAP bit for ME 12-16 | Done differently: it has one position for each ME version, which is wrong on the chipsets that differ (e.g. Comet Lake LP) |
| [358](https://github.com/corna/me_cleaner/pull/358) | Smaller FTPR on ME 11 | Not included: it also changes the meaning of `-t` and makes it ME 11 only. The size reduction could be useful, but it needs a separate option and a hardware test |
| [269](https://github.com/corna/me_cleaner/pull/269) | Search the FPT in the whole region | Not needed: the pointers of the new layout are followed. The search fails when there is more than one FPT |
| [160](https://github.com/corna/me_cleaner/pull/160) | Choose the modules to keep | Not included: useful for research, but it can easily create images that don't boot. To be reconsidered if somebody needs it |

## Closed pull requests with something useful

| PR | Subject | Here |
|----|---------|------|
| [268](https://github.com/corna/me_cleaner/pull/268) | Crash on ME 1-5 | Included |
| [288](https://github.com/corna/me_cleaner/pull/288) | `-s` must not wipe ME 1-5 | Same behavior, with a test |
| [155](https://github.com/corna/me_cleaner/pull/155) | ME read access to its descriptor | Same value |
| [282](https://github.com/corna/me_cleaner/pull/282) | HAP bit on ME 12 | Replaced by the table of the platforms |

## Issues

There were 247 open issues. The first 100 titles have been read, and only the
threads about ME 12 and later have been read in full; what they say is in
[platforms.md](platforms.md#reports-from-other-tools). The others are mostly
questions about single machines, still to be sorted.
