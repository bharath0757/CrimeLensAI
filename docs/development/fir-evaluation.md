# Stage 1 FIR evaluation

Stage 1 accepts digital PDFs, printed scans in PDFs, and PNG or JPEG scans. The Case API runs Tesseract locally with English, Telugu and Hindi language packs when a PDF page has no embedded text. Mixed PDFs can use both methods. Verify pages that have a partial or inaccurate embedded text layer against their originals. Handwriting quality and unconstrained Hindi or Telugu named-entity recognition have not been validated.

The API containers include Noto fonts for Telugu and Devanagari and use shaping when exporting those scripts to PDF. Review native-script rendering in reports during staging, especially names and passages with conjuncts.

Preview and persisted processing use the same converter. Checksums identify the original bytes. Page numbers are physical and one-based. Offsets are zero-based Unicode code-point offsets with an exclusive end. Preview pages contain the corresponding span in the converted text. Page OCR confidence is a character-weighted average of word scores; extraction confidence is a separate heuristic. Neither is a probability that a person or allegation is correctly identified.

The service limits uploads to 50 MiB, documents to 200 PDF pages and 500,000 converted characters, and OCR to 30 scanned pages per document and a 75-second recognition budget. Retry temporary capacity errors, split long scans, and manually review blank or low-quality pages. For native development install Tesseract 5 and the `eng`, `tel`, and `hin` packs, then use `OCR_EXECUTABLE` if needed. The API Docker images include these packs.

## Measure before release

1. Use an authorized, sanitized sample supplied by the record owner. Keep corpus files, annotation files, credentials, and raw OCR out of source control and shared logs. Include each language, mixed scripts, different layouts and resolutions, poor legibility, and a digital-text control group.
2. Transcribe each eligible page and annotate entity type and original passage separately from OCR output. Record unreadable and ambiguous spans. Have a second reviewer resolve disagreements before calculating accuracy.
3. Run file previews with an authorized account in the isolated evaluation environment. Measure request duration and status for each document. Compare OCR text against the reference per physical page. Use character error rate `(insertions + deletions + substitutions) / reference characters` and the equivalent word error rate. Record the normalization policy and keep native script errors visible.
4. Match predictions one to one against labeled entity type and page passage. Report precision, recall and F1; keep extraction scores for digital and scanned pages separate to distinguish OCR errors from extraction errors. Record unmatched or unreadable pages, p50/p95 latency, and timeout rate by language and scan quality.
5. Evaluate candidate links with reviewed evidence and negatives such as common locations or names. Record precision at the investigator's review cutoff and ensure each displayed link gives a source-supported explanation.
6. Set acceptance thresholds with the record owner before reviewing results. Record corpus size, language balance, build identifier, OCR version, infrastructure and approval decision. The generated test pages and existing synthetic data verify behavior and cannot establish official-FIR accuracy.
