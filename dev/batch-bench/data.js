window.BENCHMARK_DATA = {
  "lastUpdate": 1798454909934,
  "repoUrl": "https://github.com/gaspatchio/gaspatchio",
  "entries": {
    "Scenario Batch Search": [
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "matt@opioinc.com"
          },
          "committer": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "matt@opioinc.com"
          },
          "id": "ed0903dced967f4e847e6d58e3e6c5cdaa3a58f4",
          "message": "release: v0.5.3",
          "timestamp": "2026-07-08T00:06:26Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/ed0903dced967f4e847e6d58e3e6c5cdaa3a58f4"
        },
        "date": 1783469296709,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 29.864,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 950,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 454.288,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 175.8,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 217.702,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 633.8,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 210.755,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 5739.2,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "5a02e98c45f779e8734e9567afb0e326a8c50223",
          "message": "ci(release): build windows/macos wheels one interpreter per matrix leg (#15)\n\nThe v0.5.3-era wheel jobs built cp312/313/314 sequentially in one job via\n--find-interpreter. Measured on the first warm run after #12: the rust-cache\nhit exactly but windows still took 44 min (vs 51 cold), because the polars\nstack sits inside pyo3's dependency cone — every interpreter change\nrecompiles all 29 crates (~14 min), and the three sequential builds thrash\none target dir, so the saved cache only ever holds the last interpreter's\nartifacts and the expensive layer never hits.\n\nSplitting the interpreter into the matrix makes each leg build exactly one\nCPython (-i pinned to setup-python's interpreter), with its own cache key\nand artifact name. Legs run in parallel (~15 min wall-clock cold), and each\ncache holds one config so warm runs rebuild only the gaspatchio crates.\nThe release job's wheels-* download pattern picks up the renamed artifacts\nunchanged; the wheel set stays exactly cp312/313/314 per platform.",
          "timestamp": "2026-07-08T08:56:25Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/5a02e98c45f779e8734e9567afb0e326a8c50223"
        },
        "date": 1783927809038,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 30.745,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 765.1,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 470.116,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 472.9,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 223.347,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 870.6,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 216.718,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4913.1,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "5a02e98c45f779e8734e9567afb0e326a8c50223",
          "message": "ci(release): build windows/macos wheels one interpreter per matrix leg (#15)\n\nThe v0.5.3-era wheel jobs built cp312/313/314 sequentially in one job via\n--find-interpreter. Measured on the first warm run after #12: the rust-cache\nhit exactly but windows still took 44 min (vs 51 cold), because the polars\nstack sits inside pyo3's dependency cone — every interpreter change\nrecompiles all 29 crates (~14 min), and the three sequential builds thrash\none target dir, so the saved cache only ever holds the last interpreter's\nartifacts and the expensive layer never hits.\n\nSplitting the interpreter into the matrix makes each leg build exactly one\nCPython (-i pinned to setup-python's interpreter), with its own cache key\nand artifact name. Legs run in parallel (~15 min wall-clock cold), and each\ncache holds one config so warm runs rebuild only the gaspatchio crates.\nThe release job's wheels-* download pattern picks up the renamed artifacts\nunchanged; the wheel set stays exactly cp312/313/314 per platform.",
          "timestamp": "2026-07-08T08:56:25Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/5a02e98c45f779e8734e9567afb0e326a8c50223"
        },
        "date": 1784532728454,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 30.847,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 783.3,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 468.196,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 498.6,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 224.584,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 804.4,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 217.68,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4825,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "e4d56ffbf66afaf6eedf366d53a4c3e9a676a8cd",
          "message": "Issue-tracking scheme: triage labels, templates, release notes, public roadmap policy (#34)\n\n* chore(github): issue templates with auto-triage labels and release-notes config\n\nBug reports now open with bug + needs-triage applied automatically, and the\ntemplate points insurer-employed reporters at the private email intake from\nSECURITY.md. release.yml gives auto-generated release notes keyed off PR\nlabels (bug / enhancement / documentation), with ignore-for-release as the\nopt-out.\n\n* docs: public roadmap policy and bug-lifecycle trail\n\nDocuments the label lifecycle a reporter can watch (needs-triage -> confirmed\n-> pending-release -> released via milestone) and the placeholder-issue model\nfor larger features (roadmap + exploring/building/shipped), including the\ncomment-before-building note for contributors and a non-commitment disclaimer.",
          "timestamp": "2026-07-26T22:20:08Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/e4d56ffbf66afaf6eedf366d53a4c3e9a676a8cd"
        },
        "date": 1785138496733,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 30.437,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 790.8,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 459.551,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 490.5,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 213.597,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 973.4,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 206.024,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4644,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "eaf8721925694f1148c4844f1f8d2e4a75f55406",
          "message": "release: v0.7.1 — addition commutes, and panics name their column (#62)\n\nThree fixes from the v0.6.0 field-test backlog, none breaking: scalar/\nlist broadcast is order-independent for + and - (#53), plan-lowering\npanics convert to attributed SchemaErrors at the collect boundary (#54),\nand a shocks-dict ScenarioRun refuses a base table that already carries\nscenario_id (#52). Plus the event-listener 5.4.2 lock bump clearing\nRUSTSEC-2026-0221 from the main-branch scan.\n\nVersion stamps in core/Cargo.toml, bindings/python/Cargo.toml,\nbindings/python/pyproject.toml; Cargo.lock and uv.lock regenerated\n(uv lock --check passes).",
          "timestamp": "2026-08-02T09:39:56Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/eaf8721925694f1148c4844f1f8d2e4a75f55406"
        },
        "date": 1785743246849,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 32.581,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 789.8,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 485.684,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 475.4,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 235.505,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 785.4,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 228.465,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4757.9,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "0c0884e2385c1f4924f10f9d668997c56239d7d6",
          "message": "docs(skills): formula_pattern cannot signal a mixed binding — teach the distribution query (#107)\n\n* docs(skills): formula_pattern is one row's formula — teach the distribution query, not trust in the column\n\nThe conversion reference claimed formula_pattern 'reports the dominant\npattern, not the exception'; on merged mixed bindings it reports one\nrow's formula — in the observed cases the first row's, which is\nprecisely the exception (upstream: gaspatchio/xl-marinade#12, the\nschema stores a single formula id per binding). Replace the claim with\nthe defensive truth and the Counter-over-formula_r1c1 idiom the\nround-three clean-room run used to catch it.\n\nRefs #103\n\n* docs(skills): make the distribution query runnable from the binding row\n\nThe worked example bound sheet/col/first_row/last_row without saying where\nthey come from, and agent_cells_light stores col as a 1-based number — a\nreader deriving the letter from the binding address gets zero rows with no\nerror. Parse the binding's own A1 range instead; snippet executed against a\nreal IR (capital-regimes erm-153 extract) before committing.\n\nAddresses Greptile review on #107.",
          "timestamp": "2026-08-09T08:20:55Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/0c0884e2385c1f4924f10f9d668997c56239d7d6"
        },
        "date": 1786340550543,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 25.055,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 791.6,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 369.924,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 467.1,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 176.625,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 755.4,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 175.112,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4757.2,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "d7616b20f72dc0d41c87ad4c6bdc0f97c77a525c",
          "message": "release: v0.8.2 — the recursion tells the whole truth\n\nReal per-op increment emission closes the #69 arc; round_charge places ROUND on the flow as source spreadsheets do (#92); between() scope sticks to its handle (#101); truthful stubs un-blind the rollforward API (#104); shape-gated conversions (#86, #89); skill honesty (#102, #103).",
          "timestamp": "2026-08-16T08:26:56Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/d7616b20f72dc0d41c87ad4c6bdc0f97c77a525c"
        },
        "date": 1786943932319,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 32.225,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 785.5,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 491.746,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 471.7,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 233.347,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 802.2,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 224.848,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4802.1,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "03406f74d9d047f6791799e54b4d6794ef2a13b4",
          "message": "chore(release): 0.9.0 — one name, and the surfaces meet you halfway (#156)\n\nThe import is the package name (gaspatchio_core stays as a deprecated\nalias until 1.0), accumulate() broadcasts scalar multiply/add,\ncumulative_survival() accepts survival-shaped input, and the\ntruth-telling season lands: docs, tutorials, the v2 spec, and the\ndocstring harness all describe the framework that ships. Version bumped\nin both crates, the Python project, and both lockfiles; the changelog\npromotes and curates the 26 commits since v0.8.2.",
          "timestamp": "2026-08-23T07:57:46Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/03406f74d9d047f6791799e54b4d6794ef2a13b4"
        },
        "date": 1787548863212,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 32.293,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 791.1,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 478.941,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 477,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 225.713,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 782.3,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 218.2,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4781,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "03406f74d9d047f6791799e54b4d6794ef2a13b4",
          "message": "chore(release): 0.9.0 — one name, and the surfaces meet you halfway (#156)\n\nThe import is the package name (gaspatchio_core stays as a deprecated\nalias until 1.0), accumulate() broadcasts scalar multiply/add,\ncumulative_survival() accepts survival-shaped input, and the\ntruth-telling season lands: docs, tutorials, the v2 spec, and the\ndocstring harness all describe the framework that ships. Version bumped\nin both crates, the Python project, and both lockfiles; the changelog\npromotes and curates the 26 commits since v0.8.2.",
          "timestamp": "2026-08-23T07:57:46Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/03406f74d9d047f6791799e54b4d6794ef2a13b4"
        },
        "date": 1788172625999,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 31.865,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 794,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 470.996,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 487.5,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 222.568,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 802,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 215.246,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4563.6,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1788772642131,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 32.111,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 780,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 475.5,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 473.9,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 234.032,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 800.8,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 226.087,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4767.5,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1789377530245,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 18.781,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 803.2,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 568.719,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 331.2,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 126.474,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 761.4,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 124.724,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4679,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1789983324551,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 22.486,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 792.2,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 324.326,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 482.2,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 158.748,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 774.2,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 157.996,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4723.1,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1790591987691,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 31.592,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 778.5,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 472.513,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 476.3,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 229.02,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 792.1,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 220.992,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4733.1,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1791196515527,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 16.171,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 782.7,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 239.151,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 496,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 105.338,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 769.9,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 101.828,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4774.6,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1791804658668,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 31.258,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 782.2,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 467.069,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 458.8,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 226.572,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 754.3,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 219.005,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4810.8,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1792403335406,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 31.356,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 777.7,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 470.009,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 473.5,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 228.405,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 798.9,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 220.763,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4727.2,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1793008040509,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 29.744,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 771,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 451.595,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 468.3,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 210.389,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 786.6,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 203.927,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4880.7,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1793620507661,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 32.361,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 731.8,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 484.11,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 467.8,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 262.403,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 609,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 230.99,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 5061.5,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1794223674122,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 14.76,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 735.9,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 511.396,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 335,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 117.369,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 673.5,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 104.068,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 5270.2,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1794829078356,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 24.664,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 723.1,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 362.998,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 438.1,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 190.675,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 719.8,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 169.049,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 5217.1,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1795436744180,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 20.449,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 540.3,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 536.385,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 386.3,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 112.442,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 902,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 112.117,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4567.5,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "323d0931fb91e19041f80d25e13e44e3a18ea1cd",
          "message": "ci: pin GitHub Actions by hash, scope workflow token permissions (#161)\n\n* ci: pin GitHub Actions by hash, scope workflow token permissions\n\nRan the OpenSSF Scorecard CLI against this repo and the two lowest,\nconcretely-fixable scores were Pinned-Dependencies (1/10) and\nToken-Permissions (0/10):\n\n- SHA-pin every floating action tag across CI.yml, bench-pr.yml,\n  evals.yml, licence-check.yml, and security.yml. dtolnay/rust-toolchain\n  stays on @stable, annotated — no toolchain: version is set, so that\n  ref is the mechanism that tracks current stable Rust; pinning it would\n  freeze the toolchain instead.\n- security.yml: drop security-events: write — both jobs pass\n  upload-sarif: false, so the reusable workflow's SARIF step never runs\n  and the permission was unused.\n- licence-check.yml, trigger-rag-rebuild.yml: declare explicit\n  least-privilege permissions instead of relying on the repo-level\n  default.\n- evals.yml: move contents: write / pull-requests: write from\n  workflow-level down to only the jobs that actually push to gh-pages\n  or comment on PR alerts — scenario-showcase and policy-axis-sweep\n  only upload artifacts and never needed either.\n\nAlso corrected two stale version comments on already-pinned actions in\nCI.yml's release job (labelled v4/v6, actually resolve to today's v7).\n\n* fix(ci): restore security-events: write on the Security Scan workflow\n\nThe startup_failure on the previous commit's PR run confirms this:\nGitHub validates a called reusable workflow's declared job-level\npermissions against what the caller grants before the run starts, not\njust when a step actually tries to use the token. The OSV-scanner\nreusable workflow's job declares security-events: write regardless of\nupload-sarif, so the caller must grant it even though the SARIF step\nitself never executes here.",
          "timestamp": "2026-09-01T08:57:09Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/323d0931fb91e19041f80d25e13e44e3a18ea1cd"
        },
        "date": 1796046807422,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 24.566,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 733,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 367.559,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 418.3,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 172.888,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 840.3,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 170.11,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 4671.1,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "14233828889f7f66bebe9fa450eb8a957f48c09a",
          "message": "fix(grade): keep the identity export's progress off the terminal (#221)\n\n* fix(grade): keep the identity export's progress off the terminal\n\ngspio grade exports the model's graph to take its identities, and that\nexport logs \"Building calculation graph\" and \"Graph built\" at INFO. The\ncommand line keeps an export's progress off the terminal while a run's\nresults are read, through a log context the grade's export did not carry,\nso a grade wrote two stderr lines that gspio run -o does not. The export\nnow runs inside that context. The key is spelled in the grading module\nrather than imported from the command line, and a test holds the two\nspellings together.\n\nRefs #220.\n\n* test(grade): pin the probe's log level to INFO\n\nAt a caller's LOGURU_LEVEL of WARNING or above the graph's INFO lines\nare dropped with or without the fix, and the test passed proving\nnothing. The probe now runs at INFO whatever the caller's level; under\nLOGURU_LEVEL=ERROR it still fails on the earlier identity step.",
          "timestamp": "2026-12-07T12:06:37Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/14233828889f7f66bebe9fa450eb8a957f48c09a"
        },
        "date": 1796646812164,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 20.979,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 2326.4,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 313.444,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 1802.2,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 164.408,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 2699.9,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 139.24,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 7930.3,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "259a4e4dac16f84aa1c263d20491ebc4517e065e",
          "message": "fix(multistate, graph): start refusals say which policies they refuse; a category from the book names the cast that clears it (#280)\n\n* fix(multistate): say which policies a start refusal is about, as every fold refusal does\n\nA state graph valued from each policy's own start refuses a policy whose\nstart the line does not list, a policy with no start, and a policy starting\nin a clocked state with no time_in= or entry value. On Polars those three\ngave the count and the fix, and nothing a reader could filter the frame on,\nwhere every other fold refusal ends with the policies it refuses as the\nframe holds them.\n\nEach now ends the same way, by the values a filter is written with: the\nstart column as the model passed it, and a seed as the valuation was passed\nit -- \"The policies it refuses include every one holding af.status='exited';\nfilter the frame on those values to find them.\" Several unlisted starts are\njoined with \"or\". The first sentence of each refusal is unchanged, as the\nstage 4 spec words it; JAX's refusals, which name the first policy by id and\nrow, are unchanged.\n\n* fix(graph): a category the book arrives with is refused with a cast in the book, not to_text()\n\nThe calculation graph has no name for a Categorical or an Enum, and the\nrefusal's move was \".to_text() carries every value unchanged\". That is right\nfor a column the model calculated: written under the same name, the\nconverted column is the one the frame holds. It is wrong for a column the\nbook arrives with -- af.status_text = af.status.to_text() writes a text\ncolumn beside it, and the Enum still arrives, so the export (and a run on\nJAX, which goes through it) is refused again with the same advice.\n\nA category on an input node now names the cast that clears it, in the book\nbefore it becomes the frame -- book.with_columns(pl.col('status').cast(\npl.Utf8)), or the list cast for a list of categories -- and says why\n.to_text() in the model does not. A calculated category, and a column\nwritten into the plan, keep .to_text() as their move.\n\n* fix(graph): a category nested past the list depth keeps the depth refusal's move\n\nA list of categories nested deeper than the format names is refused on its\ndepth, whatever its elements are, so a cast of its elements to text would be\nrefused again. The cast in the book is now offered only where the category is\nwhat refused the column; past the depth the refusal keeps its own move.",
          "timestamp": "2026-12-12T06:37:21Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/259a4e4dac16f84aa1c263d20491ebc4517e065e"
        },
        "date": 1797272682809,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 24.596,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 2339.7,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 366.972,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 1779.3,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 190.862,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 2641.7,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 160.718,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 8050.3,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "bc80babd7835ca252f48f4d7191df445478e6c3f",
          "message": "ci(benchmarks): start each Criterion run without local baselines (#301)\n\nSince 2026-12-10 the Criterion jobs in evals.yml have stored nothing: each\nbenchmark printed \"Failed to access file .../base/sample.json\" instead of\nits result. The last stored commit is the one that moved\nSwatinem/rust-cache to 2.9.3, whose cleanup now prunes old files in the\ncached target/ by age (upstream 258712b0), which can leave a baseline\ndirectory without its sample file. The comparison reads gh-pages, so the\nlocal baselines are deleted before the run.\n\nPart of #294.",
          "timestamp": "2026-12-20T04:32:21Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/bc80babd7835ca252f48f4d7191df445478e6c3f"
        },
        "date": 1797847604592,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 21.656,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 2316.7,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 324.759,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 1762.7,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 139.979,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 3051.3,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 141.104,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 5911.9,
            "unit": "MB"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "name": "Matt Wright",
            "username": "mrmattwright",
            "email": "1277725+mrmattwright@users.noreply.github.com"
          },
          "committer": {
            "name": "GitHub",
            "username": "web-flow",
            "email": "noreply@github.com"
          },
          "id": "856a6c74721aca52370ed6ba9c32f82cf711526b",
          "message": "fix(assumptions): name a calculated key by its dimension when it misses (#317)\n\n* fix(assumptions): name the value a per-period key missed\n\nA missing key that varies by period was shown as the policy's run of values\ncut short, `(attained_age=[45, 45, … 50])`, which could leave out the one the\ntable lacks. The message now gives the key in the period that missed,\n`(attained_age=48)`, and the same for a rate inside a StateGraph, whose\nrefusal no longer has to call the keys a sample.\n\nA key two lookups share arrives under a name Polars made up. It is named by\nthe table's own key column.\n\nServes \"LLM-shaped from the inside out\": the message says the next move.\n\n* docs(changelog): number the missing-value entry\n\n* style(tests): format the fold refusal test\n\n* fix(assumptions): compare missed keys before writing them out\n\nA book that lacks one age misses it once for every policy and period that\nreaches it, and each miss was formatted before it was found to be a repeat.\nThe values are now compared first, so refusing costs about what it did.\n\nDrops the special case for a key two lookups share: such a key already\narrives under the name it had, and the engine's own name was never shown for\nit. Adds tests for a null and a NaN key, and records the StateGraph wording.\n\nServes \"LLM-shaped from the inside out\": the message says the next move.\n\n* fix(assumptions): name a calculated key by its dimension when it misses\n\nA key such as af.issue_age + af.month // 12 took the name of its first\ncolumn, so a missing attained age was reported as an issue_age and sent\nthe reader to the wrong column. The message now names the table's\ndimension. A key that is a column, or a state graph's own value, keeps\nthe name the model wrote, and the lookup answers in the same column as\nbefore.\n\n* docs(changelog): number the entry\n\n* chore(version): 1.2.1, and gaspatchio-jax 0.3.1 pinned to it\n\nThe engine pins the core exactly, and the published gaspatchio-jax 0.3.0\npins gaspatchio==1.2.0, so gaspatchio[jax]==1.2.1 could not install\nwithout an engine that names 1.2.1. The engine's code is unchanged.\n\nThe lockfiles, the engine's coverage manifest, the conformance index that\nembeds it, and the tiers fixture with its seal move with the two numbers.\nNo dependency moves.\n\n* fix(assumptions): state which keys are renamed in a miss, and test two keys\n\nA miss on a calculated key changes the first line of the message too, and\ntwo calculated keys on one dimension now share it. The changelog said\nneither. An interpolated lookup reads the names as optional, as a plain\nlookup does.\n\n* fix(assumptions): drop needless borrows and add the missing licence line",
          "timestamp": "2026-12-27T20:06:34Z",
          "url": "https://github.com/gaspatchio/gaspatchio/commit/856a6c74721aca52370ed6ba9c32f82cf711526b"
        },
        "date": 1798454906784,
        "tool": "customSmallerIsBetter",
        "benches": [
          {
            "name": "Batch Search/1K-100sc-auto-wall",
            "value": 21.309,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-100sc-auto-peak",
            "value": 2189.6,
            "unit": "MB"
          },
          {
            "name": "Batch Search/1K-100sc-checksum",
            "value": 1,
            "unit": "bool"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-wall",
            "value": 321.826,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/1K-1000sc-auto-peak",
            "value": 1843.9,
            "unit": "MB"
          },
          {
            "name": "Batch Search/10K-100sc-auto-wall",
            "value": 142.106,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/10K-100sc-auto-peak",
            "value": 3160.1,
            "unit": "MB"
          },
          {
            "name": "Batch Search/100K-10sc-auto-wall",
            "value": 137.009,
            "unit": "seconds"
          },
          {
            "name": "Batch Search/100K-10sc-auto-peak",
            "value": 6344.5,
            "unit": "MB"
          }
        ]
      }
    ]
  }
}