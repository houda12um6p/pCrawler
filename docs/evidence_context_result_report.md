# Evidence context enrichment results

## Change and measured provenance

The monitor now parses at most one short-lived stack sample for each monitored API in each document. It records only a sanitized script origin/path and a category. A local external script was identified as same-origin; an inline invocation was identified by a frame matching the document URL. The full stack, function names, line/column numbers, source text, arguments, and return values are not exported. Missing stack data remains an ordinary API observation with provenance marked `unknown`.

The fresh controlled attribution crawl recorded two API events: one `toDataURL` and one `getImageData`, both in the inline fixture document. Enriched evidence retained both counts and the same finding IDs as evidence built from the same crawl after removing the new provenance fields. The evidence builder validates the frame URL again, removes credentials, query strings and fragments, and derives the origin relationship against the recorded document URL. Provenance does not affect action windows, navigation uncertainty, validator output, or finding identity.

## Privacy and execution behavior

The local checks inserted stack text, credentials, secret query values, a request body, a cookie, and a raw data URL into synthetic raw events. None appeared in the derived finding. The check also confirmed that `toDataURL` output, `getImageData` dimensions/data length, and the thrown `IndexSizeError` name/message matched between monitored and provenance-disabled contexts. With 200 `getImageData` calls, both modes recorded exactly 200 events; callsite sampling occurred only once for that API/document.

Five interleaved timings per mode on the same local fixture produced overlapping ranges. Across two invocations, median enabled-minus-disabled differences were approximately -0.35 ms and +0.31 ms for the 200-call operation. This is too small and variable to support a general performance claim. The measurement does not represent arbitrary sites or high-frequency workloads.

## Agent 2 check

Two same-crawl evidence variants were analyzed: original (no callsite field) and enriched. Each contained the same two findings, event counts, paths, and validation context. Original provenance was `unknown`; enriched provenance was measured inline/same-origin. Application function, related API sequence, data transmission, and script purpose remained unavailable. The deterministic baseline returned `insufficient_evidence` for all four annotations.

The local Qwen demonstration made four calls total, two per variant, with `qwen2.5:3b`. All four proposals fell back to the deterministic annotation after contract rejection. Original proposals included one insufficient-evidence proposal and one fingerprinting-related proposal; enriched proposals were fingerprinting-related for both findings. These are descriptive outputs for two controlled fixture findings, not an accuracy evaluation. They show no increase in accepted, grounded classifications and illustrate why a script frame cannot establish purpose. A direct guard check also confirmed that callsite provenance alone cannot satisfy the fingerprinting-related sufficiency guard.

Artifacts are retained under `data/raw/evidence_context/`: the crawl, original and enriched evidence, and the two annotation outputs. The existing taxonomy and guard were not changed.

## Remaining limits and next step

The frame may be an immediate caller or document location, not the ultimate responsible script. Cross-origin and inline labels do not establish ownership or intent. The evidence still lacks reliable causal correlation across APIs, application-purpose context, and request-to-event or payload linkage. Missing transmission evidence remains unknown. For Agent 3, use the added context as optional provenance only, retain abstention and the current purpose guard, and define a new independent evaluation set before making any classification-performance claim.
