# SpecCipher v2.0 validation

## 500-page and 100 MB stress test

Ran the work on Windows in CPU mode against candidate
`bis_civil_nbc_20261213_r3`. The composite fixture used pages and
recurring text blocks from the Botanical Survey of India, ESIC and
Himachal Pradesh SHIVA tenders, plus bilingual OCR and conflict controls.
PDF comments raised the exact upload size to 100,000,000 bytes. This tests
the transport size and mixed-document processing with 24 OCR pages.
It does not measure a 500-page fully scanned tender.

| Check | Observed result |
| --- | --- |
| 500 pages and exactly 100,000,000 bytes | Local upload returned HTTP 202. The saved PDF matched the input SHA-256. |
| 100,000,001 bytes | HTTP 413. |
| 501 pages | HTTP 422. |
| Page recovery | 500 distinct page checkpoints spanning pages 1–500. SQLite integrity check returned `ok`. |
| Pause and restart | Browser reopened a paused job at 500 saved pages and 1 analyzed clause, then resumed it without uploading again. |
| Pause while busy | Browser showed “Pausing after current step,” then “Paused” when the count reached 2 analyzed clauses. |
| OCR and completion | Browser displayed English and Hindi text and page previews on pages 11 and 500. The approved scan on page 11 returned IS 875 Part 3 with evidence from page 3 of the standard. Final state was 623 analyzed and 71 held. |

The browser automation file picker expired during the limit-size
transfer. The exact-size and over-limit uploads therefore used the
same local HTTP endpoint through curl. Pause, restart, review, and results
were checked in the browser. No independent OCR accuracy score or
comparative throughput measurement was taken.

Fixed the premature paused label, added bounded reuse of exact
recommendation queries within a job, and slowed polling while the workspace
is idle. Each occurrence retains its own page and saved result. The Python
regression covers the pause transition and verifies one inference call for
three identical clauses.

The fixtures and source-page manifest are in
`.tmp/v2-tender-stress-20261215/`. With that directory's saved state
selected, the test ran via the standard launcher on port 5085.

```powershell
$env:SPEC_CIPHER_TENDER_WORKSPACE = "$PWD\.tmp\v2-tender-stress-20261215\state"
$env:SPEC_CIPHER_TESSDATA = "$PWD\.tmp\spec-cipher-v2-tessdata"
.\.venv\Scripts\python.exe -m scripts.launch_local --release .tmp/bis-next-20261213/releases/CURRENT --port 5085 --device cpu --no-browser
```

In a fresh test workspace, post the multipart fixture to
`http://127.0.0.1:5085/v1/tenders`, then open `/tenders.html` and select
the job. Use a fresh workspace for each repeat to avoid mixing checkpoints.

```powershell
curl.exe --form "file=@.tmp/v2-tender-stress-20261215/representative-500-pages-100MB.pdf" http://127.0.0.1:5085/v1/tenders
```

## Background PDF workflow

Verified in the browser against candidate r3 with a generated three-page
PDF. The first two pages supplied conflicting values in English and Hindi
under the same clause number. The third page contained raster English and
Hindi. The UI displayed the source preview, held four clauses for review
and saved the confirmed wind-load text. The server stopped while that
clause was queued. A new server process reopened the workspace, resumed the
saved analysis and returned IS 875 Part 3 with page 3 evidence. The result
remained visible after a browser reload.

Workspace tests exercise restart from an interrupted page and from a
failed analysis step, review persistence, access controls and rejection
of 501 pages. The 500-page and 100 MB throughput targets still require
hardware testing on representative PDFs. OCR requires review because
the current extraction interface supplies no confidence scores.

## Local feasibility

- Candidate `bis_civil_nbc_20261213_r3` mounted on loopback and passed all 31 development queries on CPU when run on its own.
- The first browser request took 48 seconds on the backend. The browser hit its 30-second limit and submitted a second request through the legacy endpoint. The v1 browser client now allows 90 seconds and uses the legacy endpoint only if the v1 route is missing or disallows POST. It uses the API citation pages and leaves unknown pages empty.
- In the browser retest, the cold v1 request completed in 49.4 seconds. The first result was IS 875 Part 3 with page 3. NBC was second with page 196. The explanation service was unavailable in that run and the recommendations stayed visible.
- PyMuPDF 2.1 with the [Tesseract fast 4.1.0 language data](https://github.com/tesseract-ocr/tessdata_fast/tree/4.1.0) recovered the sample English and Hindi on raster and mixed pages. It joined some Hindi words and inserted line breaks. The check ignores whitespace and verifies the characters and units. This is a feasibility check on generated pages.
- Local Ollama model `qwen3:4b-instruct-2507-q4_K_M` translated one Hindi construction sample and preserved 25 mm. Clause integration, confidence and conflict detection still need verification.
- The Windows launcher verified and served r3 on port 5083 in CPU mode. The launcher was tested with browser opening disabled. The live browser test used the same backend and release on port 5082.

```powershell
node --test tests/frontend/api.test.cjs
.\.venv\Scripts\python.exe -m scripts.check_tender_ocr .tmp/spec-cipher-v2-tessdata
.\.venv\Scripts\python.exe -m scripts.check_civil_ranking .tmp/bis-next-20261213/releases/CURRENT
```

## Public tender leads for independent review

These sources are intake leads. Select and label clauses against the original document and its referenced editions before using them to score the release.

| Source | Potential coverage |
| --- | --- |
| [Himachal Pradesh SHIVA civil tender](https://hpshiva.hp.gov.in/cms/media/sj1fmit4/tender-document.pdf#page=159) | Seismic design, loads and liquid-retaining concrete. Local PDF opened with 846 pages and exceeds the planned upload page limit. Use selected clauses for the benchmark. |
| [Botanical Survey of India tender](https://bsi.gov.in/uploads/documents/advertisments/tenders/english/BSI.pdf#page=104) | Concrete and civil works. Local PDF opened with 329 pages. |
| [Municipal Corporation of Greater Mumbai technical bid](https://portal.mcgm.gov.in/irj/go/km/docs/documents/Tenders/ETH/ETH_8800649919_Tech_ME.pdf#page=350) | NBC and fire suppression. Public PDF opened with 473 pages. |
| [ESIC civil tender](https://esic.gov.in/attachments/tenderfile/4a66f3784e65c556928b72856579c338.pdf#page=2) | Civil work specifications and administrative clauses. Local PDF opened with 245 pages. |
| [Bihar bridge construction archive](https://brpnnl.bihar.gov.in/Archivetenderprocecomt.aspx) | Hindi tender discovery. Select technical documents with sufficient clause text. |

### First draft of the clause review queue

These are physical pages in the Botanical Survey of India tender. The references come from the tender text. The eventual expected answers need the applicable edition, supporting BIS page and engineering review. None of these rows has been scored.

| Tender page | Requirement topic | Reference in tender |
| --- | --- | --- |
| 102 | Acceptance tolerances for reinforcement | IS 1786:2008 |
| 104 | Concrete mix design | IS 10262, IS 456 and IS 4926 |
| 106 | Concrete acceptance | IS 456:2000 clause 16 |
| 124 | Seismic design | IS 1893, latest revision requested |
| 142 | Tremie placement | IS 456:2000 |
| 161 | Wind speed condition | IS 875 Part 3 |
| 174 | Aggregate for concrete | IS 383 |
| 179 | Design loads for the specified system | IS 875 Part 3 |
