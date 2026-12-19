# SpecCipher readiness and BIS source register

13 December 2026 · baseline `4c396ee` · release `release_bis_core_v2`

## NBC candidate and amendment reconciliation

The second Downloads intake verified IS 1893 Part 1:2016 (44 physical
pages), IS 13920:2016 (33) and IS 875 Part 3:2015 (62). Their original
SHA-256 fingerprints are recorded in the candidate's source catalog.
Reaffirmation years identify a review and do not change a standard's
edition. In particular, the earlier IS 1893:1984 download is excluded.

The private staging workspace is `.tmp/bis-next-20261213/`. The
`amendment-ledger-r3.json` records all nine amendment sheets reviewed
against IS 1893 Part 1, IS 13920, IS 875 Part 3, IS 3370 Part 1 and IS 383.
It records printed targets, physical pages, held chunks and amendment
source hashes. The IS 1893 printing needs a nonuniform page map. The
IS 13920 reprint already carries both amendment sheets, so its evidence
cites the bundled pages. The other amendment sheets are supplemental
sources with individual physical page coordinates.

The candidate withholds original chunks that cross page targets covered
by an amendment. It also withholds earlier amendment material that is
overridden by a later sheet. IS 1893 Amendment 1 retains the unaffected
instructions on its single page and omits the superseded instruction for
clause 7.6.2(b). For IS 13920 and IS 875, the hold is page-level where
earlier sheets contain overlapping revisions. Page holds can withhold
unaffected text on the same page. Clause-level consolidation and
review of tables and figures remain open. The original source bytes
are unchanged.

Candidate `bis_civil_nbc_20261213_r3` passed SQLite, FTS5, FAISS and release
integrity checks. It has 12 eligible standards, 2,459 reference stubs and
15,781 aligned chunks and vectors, including all 13,079 NBC chunks in the
volume-checked review catalog. The index uses the cached BGE-M3 snapshot
`5617a9f61b028005a4858fdac845db406aefb181`. The build reused 2,419 exact
texts from the previous candidate and used checkpointed CPU and CUDA
embeddings for the remaining texts. CUDA encoding completed with isolated
PyTorch `2.14.1+cu130` on the RTX 5060 after serial loading resolved a
host-memory failure. The repository's serving pointer is unchanged.
Editorial quality remains unassessed.

Direct dense retrieval found NBC at physical page 865 in Volume 1 for the
steel probe and physical page 2514 in Volume 2 for the plumbing probe.
The original API run placed IS 13920, IS 875 Part 3 and IS 1893 Part 1
at ranks 1, 2 and 4 respectively. The latter two had only a heading in
their scope fields. NBC had 3,401 characters of scope and 36 of the first
50 wind hits and 31 of the first 50 earthquake hits. Short headings
also earned higher Jaccard scores than longer clauses.

### Civil ranking validation

The fixed development set improved from 23/31 at the decision boundary
to 31/31 through the mounted v1 API. All 28 positive cases returned the
expected first standard with evidence, including four NBC cases. Three
unrelated requests returned no match. The set covers all 12 eligible
documents. The checks use cached BGE-M3 on CPU and token overlap for
reranking. They do not establish accuracy on unseen tenders.

IS 1893 Part 1 and IS 875 Part 3 now lead their respective queries with
NBC second. The IS 13920 beam and column query recovered Amendment 2
on page 31. Review actual clause support before relying on that result.
Outstanding promotion work includes repairing incomplete scopes, reviewing
held pages and validating evidence on independently labelled tenders.
The release files and quality flag remain unchanged.

```powershell
.\.venv\Scripts\python.exe -m speccipher.cli.manage release verify .tmp/bis-next-20261213/releases/CURRENT
.\.venv\Scripts\python.exe -m scripts.check_civil_ranking .tmp/bis-next-20261213/releases/CURRENT
```

## Expanded candidate and authorized downloads

The operator supplied five full BIS PDFs for local indexing. The original
files and SHA-256 fingerprints are in the ignored workspace
`.tmp/bis-expanded-20261213/`. Physical page counts and edition covers were
checked. The text-only derivatives omit the personalized download notices.
The original PDFs retain their watermarks and byte-identical hashes.

Candidate `bis_civil_expanded_20261213` passed the publisher and release
integrity checks. It has 11 eligible standards, 269 reference stubs and
3,086 aligned chunks and vectors. Of those rows, 2,462 reused vectors from
the previous candidate by exact text. The cached BGE-M3 model encoded 589
distinct new texts. The repository's active release pointer is unchanged.

The mounted candidate returned all four expected standards with page evidence
and abstained on an unrelated cloud-storage query. IS 3370 Part 1, IS 383 and
IS 10262 ranked first in their own probes. IS 2062 Part 1 ranked second behind
IS 1786 on the hot-rolled structural steel query. Keep that case for ranking
evaluation before promotion.

```powershell
.\.venv\Scripts\python.exe -m speccipher.cli.manage release verify .tmp/bis-expanded-20261213/releases/CURRENT
```

| Verified full PDF | Physical pages | Placement |
| --- | ---: | --- |
| IS 3370 Part 1:2021 | 28 | Replaces 2009 in the expanded candidate. Amendment 1 still needs clause reconciliation. |
| IS 2062 Part 1:2025 | 18 | Included in the expanded candidate. The sparsity check flagged physical page 17, which is marked intentionally blank. |
| IS 383:2016 | 21 | Included in the expanded candidate. Amendments 1 and 2 still need clause reconciliation. |
| IS 10262:2019 | 44 | Included in the expanded candidate. |
| SP 7:2026, Volumes 1 and 2 | 2,999 | In the local lexical review catalog, pending dense indexing and table and figure evidence review. |

The combined NBC PDF places the second volume divider at physical page 1520.
Extraction retains absolute physical page numbers. Detecting sections
separately per volume produced 5,949 chunks for Volume 1 and 7,130 for Volume
2, with zero chunks spanning the boundary. The review catalog passed SQLite
and FTS5 integrity checks. The structural and plumbing probes located physical
pages 697 and 2583 respectively. Rendered previews of the 32 sparse-text
pages showed two covers and 30 blank or intentionally blank pages.

Still needed are full PDFs for **IS 1893 Part 1:2016**, **IS 13920:2016**
and **IS 875 Part 3:2015**. The supplied IS 1893 PDF is the 1984 edition
reaffirmed in 2022. The three older editions previously indexed remain in
the candidate for evaluation and require current-edition confirmation for use.

## Candidate release and official intake

Candidate `bis_civil_candidate_20261213` is under
`.tmp/bis-candidate-20261213/data/releases/`. The normal assembly and SQLite
builder rebuilt the catalog and chunk payload from copies of the eight local
canonical records. Its `chunks.jsonl` has the same SHA-256 as the verified
active release, so the candidate reuses that release's FAISS vectors and
ordered chunk ID map. The candidate was promoted inside its own workspace
and passed the publisher's FTS5 integrity check and subsequent verification.
It contains 8 eligible documents, 197 stubs and 2,548 searchable chunks.

Against the candidate, the application ranked IS 456 first for the concrete
probe and cited standard page 24. It ranked IS 875 Part 3 first for the
wind-load probe and cited standard page 17. The cloud backup probe abstained.
The live `data/releases/CURRENT` still selects `release_bis_core_v2`.
Edition currency, amendment integration and recommendation accuracy remain
unassessed.

```powershell
.\.venv\Scripts\python.exe -m speccipher.cli.manage release verify .tmp/bis-candidate-20261213/data/releases/CURRENT
```

The BIS browser portal yielded 21 amendment PDFs across the baseline and
IS 383. The files total 79 pages and are staged with hashes in
`.tmp/bis-official-intake/verified-amendments.json`. Early IS 456 sheets were
checked visually because their embedded text is noisy. The official amendment
No. 6 cover says June 2024.

| Input group | Verified downloads and full PDFs still needed |
| --- | --- |
| Existing eight standards | Downloaded every amendment listed in the BIS records checked for IS 456:2000 (1–6), IS 800:2007 (1–2), IS 1786:2008 (1–4), IS 1893 Part 1:2016 (1–2), IS 13920:2016 (1–2), IS 3370 Part 1:2021 (1), and IS 875 Part 3:2015 (1–2). IS 2645:2003 showed zero. Need full copies of the newer editions for IS 1893, IS 13920, IS 3370 and IS 875. The other four base editions are already local. |
| Structural steel expansion | Need **IS 2062 Part 1:2025** for hot rolled medium and high tensile steel. The portal labels IS 2062:2011 withdrawn on 29 June 2026 and lists Part 2:2026 for quenched and tempered products. |
| Concrete aggregates | Need **IS 383:2016**. Both amendments are staged. |
| Mix proportioning | Need **IS 10262:2019**. The portal showed zero amendments. |
| Multi-volume building requirements | Need **SP 7:2026, Volumes 1 and 2**. The BIS sales listing identifies the two-volume publication as National Building Construction Standards 2026 and requires login for download. |

Treat amendment sheets as edits against their verified base clauses. Keep
them out of the primary recommendation index as standalone standards.

## Phase A and corpus follow-up

The tender endpoint now accepts searchable PDFs and UTF-8 text, enforces
explicit size and processing limits, and returns both tender page numbers
and evidence from the existing recommendation engine. Recheck with
`pytest tests/e2e/test_tier3_combinations.py -k tender`. The completion
gates below record the original audit findings.

The BIS projection now normalizes parsed reference identifiers and excludes
unindexed generic tokens such as addresses. Reprojecting the eight local
canonical files produced eight eligible documents, 197 reference stubs and
478 relationship rows. New builder reports label editorial quality as
`NOT_ASSESSED`. The historical release still carries its original report.

### Edition and amendment evidence

These are intake findings. A notice can establish that a revision or
amendment exists. Confirm what each PDF incorporates before indexing.

| Local source | Finding and intake action |
| --- | --- |
| IS 456:2000 | The BIS record lists six amendments. The final amendment No. 6 PDF from the browser is dated June 2024. Compare the sheets against the local base PDF. |
| IS 800:2007 | [February 2024 Gazette notice for amendment No. 2](https://egazette.gov.in/WriteReadData/2024/252341.pdf#page=2). Obtain the amendment text and check the local PDF. |
| IS 1893 Part 1:2002 | The [November 2025 establishment notice](https://egazette.gov.in/WriteReadData/2025/267696.pdf#page=2) was withdrawn by [HQ-PUB-BIS (1452)](https://egazette.gov.in/WriteReadData/2026/270643.pdf). Verify the live BIS entry and the 2016 edition's amendments before selecting a replacement for 2002. |
| IS 13920:1993 | [BIS lists IS 13920:2016 and amendment No. 2](https://standards.bis.gov.in/website/standard-details?encryptedId=eyJpdiI6Ik9yaTN1NC9ERTFvYVN5b1UwTG1ZUVE9PSIsInZhbHVlIjoiRHdrTlIzRloyOXg1WXFqMUN6ZTVBdz09IiwibWFjIjoiNmM5NTg5NzU4ZTIwOTNlMDkwMjcyZDg1MzM1MjEzMmNlNGYwMjc2MGVjMWFjYjM2ODdjYWRhOGQyNzE2MDU1NiIsInRhZyI6IiJ9). Check whether a subsequent publication changes the selection. |
| IS 3370 Part 1:2009 | [BIS committee register](https://www.services.bis.gov.in/php/BIS_2.0/bisconnect/pow_new/Pow/download_pow_pdf_dept_commtt/63/190/#page=5) lists the 2021 second revision and one amendment. Acquire both and review Part 2 for reinforced-concrete coverage. |
| IS 1786:2008 | [BIS implementation guidance](https://services.bis.gov.in/tmp/GG_IS_1786_06082019.pdf#page=2) identifies amendment No. 4. Check the complete set against the local PDF. |
| IS 2645:2003 | [BIS January 2019 product manual](https://www.bis.gov.in/wp-content/uploads/IS-2645-Product-Manual.pdf#page=1) records zero amendments at publication. Confirm present status and compare the base PDF. |
| IS 875 Part 3:1987 | [BIS lists the 2015 edition and amendment No. 1](https://standards.bis.gov.in/website/standard-details?encryptedId=eyJpdiI6Ik9ZZXZxVC9pWkJhZWorZjFBejJmb3c9PSIsInZhbHVlIjoidjZkeXJEeEpHeS9oT1dPQnR3cWVrdz09IiwibWFjIjoiMWZhYzY4MGUxOGRjNmZkNzQ5ZWUyZWNhM2NhMDZmM2IzNDIxMDc2NTdjMzJkYWEzMzc5ZjM5OTM5OGRkN2NlYSIsInRhZyI6IiJ9). Acquire the edition and amendment before replacing 1987. |

### Expansion decisions in priority order

1. Close the eight edition and amendment checks above.
2. Acquire IS 2062 Part 1:2025, which BIS lists for hot-rolled medium and
   high tensile structural steel. Confirm the transition from IS 2062:2011.
   [BIS lab scope](https://lims.bis.gov.in/home_lab_scope/1303/)
3. Acquire IS 383:2016 and its official amendment set. [BIS standard record](https://standards.bis.gov.in/website/standard-details?encryptedId=eyJpdiI6IkJGQnhNK2JCWkJndTE1SEhZRUd4VWc9PSIsInZhbHVlIjoiVHFaUzVBOTlxanRTcmlmSHNDYnFCZz09IiwibWFjIjoiOWJmYjU2YjA4MGQ1OTBkYTNlNGViMjlmM2UwOTAwN2NkN2QzYzcxYjMwZjlkMjExY2YzYzhiM2U2MjBjYWUzMiIsInRhZyI6IiJ9)
4. Acquire IS 10262:2019 and verify amendments. [BIS civil engineering list](https://www.bis.gov.in/wp-content/uploads/2021/09/Indian-Standards-in-PHEDs.pdf#page=3)
5. Use the two-volume SP 7:2026 sales record for current multipart intake.
   The [BIS NBC 2016 overview](https://www.bis.gov.in/standards/national-building-code/?lang=en)
   describes the earlier edition. Record offsets from the acquired copies.

Official manuals, notices and discovery material retrieved during this pass
are held under `.tmp/bis-official-intake/` with source URLs and file hashes.
The original IS 456 and IS 1786 direct links returned HTTP 404. The browser
portal supplied their amendment sheets. Full replacement and expansion standards
remain pending acquisition through [BIS Know Your Standard](https://www.bis.gov.in/know-your-standard/?lang=en).

## Initial audit

The narrow civil engineering text demo works on sample queries. Hold sign-off
for the README's full tender, evidence and multi-volume claims. The roadmap
checks 16 of 17 boxes. These are unequal tasks and several checked capabilities
still have acceptance gaps.

## Verified locally

- 410 tests passed, one optional CUDA module skipped. Compilation passed.
  Import Linter kept all four contracts. Ruff reported 154 findings and 97
  files needing formatting. In particular, the fingerprint mismatch path
  references an undefined exception at `retrieval/pipeline.py:117`.
- Release verification passed. SQLite contains eight eligible documents,
  255 ineligible stubs and 2,548 indexed chunks. The first default
  `GET /v1/standards` result was the stub `ABOUTY-Y`. The builder writes
  a literal quality pass at `scripts/build_release.py:184`. File integrity
  alone cannot establish edition currency, extraction quality or relevance.
- In-process requests against the mounted app returned HTTP 200 for
  `/health/ready` and all four `POST /v1/analyze` probes. First evidence
  came from IS 456 for “Plain and reinforced concrete code of practice”
  and IS 875 Part 3 for “Wind loads on buildings and structures”.
  “general-purpose centrifugal pumps for industrial water service” and
  “cloud storage subscription for email backups” returned no match.
  These probes do not measure accuracy or validate the cited clauses.

## Completion gates in recommended order

1. **Tender input.** A multipart upload of the 1,457,584-byte IS 2645 PDF
   returned HTTP 413. The default request limit is 16 KiB
   (`src/speccipher/config/settings.py:65`). Even below that limit,
   `src/speccipher/api/app.py:729–760` treats file bytes as UTF-8, takes
   five paragraphs and runs lexical search. Six text paragraphs returned
   five. Require bounded PDF extraction, explicit limits, page evidence
   and a regression case with the relevant clause beyond paragraph five.
2. **Source and evidence quality.** Review the queue below, resolve noisy
   references and edition aliases, and test that no stub can win. Check
   cited pages against PDFs and run a reviewed set of positive, ambiguous
   and out-of-scope requirements. Agree on acceptance thresholds before
   scoring. Preserve historical editions separately.
3. **Acceptance and CI.** The browser runner stops at the missing legacy
   four-file index (`scripts/e2e_smoke.py:107–122`). Its default positive
   pump query also misses this release. Exercise CURRENT with an in-scope
   positive and an abstention, verify browser evidence and explanation
   fallback, resolve lint and formatting, then rerun CI and GPU checks.
4. **Multi-volume delivery.** Demonstrate an additional publication with
   declared page offsets, missing-volume behavior, correct citations and
   a separate candidate release. Verify rollback before adoption.

## Local source review

All eight local PDFs matched the configured byte sizes, canonical SHA-256
fingerprints and catalog source records. The configured mirror in
`scripts/fetch_official_bis.py` is a discovery lead. The actual acquisition
URL, rights, current BIS status and complete amendment history remain unknown.
Years below come from local canonical metadata. Page numbers are physical,
one-based PDF pages. Review locations come from sparse-text warnings and
thumbnail inspection, not a full transcription audit.

| Local record | Pages | Priority review beyond blank-looking pages 2–3 |
| --- | ---: | --- |
| IS 13920 (1993) | 24 | Check edition |
| IS 1786 (2008) | 22 | Check amendments |
| IS 1893 Part 1 (2002) | 45 | Maps on 9, 34, 35 |
| IS 2645 (2003) | 16 | Check amendments |
| IS 3370 Part 1 (2009) | 23 | Check edition and related parts |
| IS 456 (2000) | 114 | Recover text on 18–20 |
| IS 800 (2007) | 158 | Check amendments |
| IS 875 Part 3 (1987) | 67 | Map on 13, figures/tables on 21, 49, 55 and text on 67 |

## Acquisition queue

Use [BIS Know Your Standard](https://www.bis.gov.in/know-your-standard/?lang=en)
for each identifier, including the eight above. Record the exact edition,
amendments, source URL, access date, rights, SHA-256 and page ranges for
each authorized file. Leave unknowns null. Keep unreviewed files outside
`officialBIS/`. Discovery documents below must stay out of the standards index.

| Priority | Search target | Reason and discovery evidence |
| --- | --- | --- |
| First | IS 875 Part 3 | The demo serves 1987. [BIS steel design guide](https://www.bis.gov.in/wp-content/uploads/2025/03/news_2024-10-24.pdf#page=11) cites 2015. Verify amendments before selection. |
| Next | IS 2062 | Three distinct catalog source codes reference this target. [BIS product manual](https://www.bis.gov.in/PDF/cart/PM_IS_2062.pdf) is a lookup aid. |
| Next | IS 383 and IS 10262 | Extend concrete coverage to aggregates and mix proportioning. [BIS civil engineering list](https://www.bis.gov.in/wp-content/uploads/2021/09/Indian-Standards-in-PHEDs.pdf#page=3) lists 2016 and 2019 respectively. Verify editions again at intake. |
| Multi-volume pilot | National Building Code of India | Use the [BIS NBC overview](https://www.bis.gov.in/standards/national-building-code/?lang=en) to identify volumes. Obtain authorized copies and verify boundaries before assigning offsets. |

## Reproduction in PowerShell

Run from the repository root with the existing environment and local data.
The last command creates a new **review** snapshot and updates only
`.tmp/bis-review/CURRENT`. It uses paragraph chunking without table
extraction or inferred identifiers. This run produced 1,296 review chunks
across 469 pages with zero duplicates or failures and 27 sparse pages.
The serving builder reads `corpus/data/documents/*.json` separately.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m compileall -q corpus retrieval intelligence backend tests src
& $py -m pytest tests -rs -p no:cacheprovider
& $py -m speccipher.cli.manage release verify data\releases\CURRENT
.\.venv\Scripts\lint-imports.exe
& $py -m ruff check . --statistics
& $py -m ruff format --check .
& $py scripts/e2e_smoke.py --artifacts-dir ".tmp/smoke-$(New-Guid)"
& $py -m speccipher.cli.manage ingest --profile examples/ingestion/bis_review.toml --check
& $py -m speccipher.cli.manage ingest --profile examples/ingestion/bis_review.toml
```
