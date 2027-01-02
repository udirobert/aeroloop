---
title: "Naming the consultancy page: slug, title, offer language"
date: 2027-01-02
mode: research
method: Parallel Search API (advanced mode) on landing-page URL practice and UK buyer vocabulary, plus this site's own slug conventions. Companion to sales-cycle-consultancy-2027-01.md.
decision: slug /consultancies; title "For dust-monitoring consultancies — AeroLoop"; not in primary nav.
---

# Naming research — the consultancy page

## Decision

- **URL:** `/consultancies`
- **Browser title:** `For dust-monitoring consultancies — AeroLoop`
- **On-page eyebrow:** "For construction & demolition dust consultancies"
- **Offer noun:** "verification appendix" (the existing artifact name)
- **Nav:** absent from primary nav by design; `Evidence` marked as its
  section; linked from outreach email and the Evidence hub footer.

## Why (evidence)

1. **Audience-named slugs are the standard B2B pattern**, and fit this
   site's existing terse style (`/nearby`, `/evidence`, `/east-africa`,
   `/stories/the-swing`). Role/industry landing-page sets commonly use
   `/for/<role>` and `/industries/<name>` paths [1]; short lowercase
   hyphenated paths naming the audience/offer on the same domain are the
   recommended form, with campaign parameters in the query string rather
   than the path [2]. `/consultancies` is the shortest form of that
   pattern and matches our own conventions; `/for-consultancies` was
   rejected only on length/consistency, not principle.
2. **Buyers' vocabulary is "construction dust monitoring".** UK providers
   name the service Construction Dust Monitoring / Construction Boundary
   Dust Monitoring, sold for Section 61 consents and IAQM-aligned planning
   conditions [3][4]. The page therefore leads with that noun phrase
   ("Your boundary monitors, checked against the reference") rather than
   inventing a category name. A slug like `/construction-dust-monitoring`
   was rejected: it would impersonate the monitoring service itself
   (which AeroLoop does not sell) and compete head-on with suppliers'
   service pages.
3. **"Verification" and "audit" carry accredited meanings.** In GHG
   practice, verification is the exacting ISO 14064-3 process [5];
   "environmental auditor verification" denotes an accredited auditor's
   confirmation [6]. AeroLoop is neither accredited verifier nor
   environmental auditor, and our claims discipline (D1/D2,
   `docs/design/review-2027-01.md`) forbids implying otherwise. Hence:
   "verification appendix" survives only as the name of the *document*
   (an indicative appendix, labelled as such on the artifact), while the
   service framing is "independently checked/audited monitors" with the
   not-certification limits stated on the page. Slugs `/verification`
   and `/audit` were rejected on this ground, not aesthetics.
4. **The slug's job is the forward.** The first click comes from a named
   email; the decisive click is a colleague forwarding the link to a QA
   lead or director. One audience word in the path plus the eyebrow
   ("For construction & demolition dust consultancies") tells that second
   reader instantly whether the page is for them — the committee-routing
   function evidenced in sales-cycle-consultancy-2027-01.md §4.

## Rejected alternatives, for the record

| Slug | Why not |
|---|---|
| `/for-consultancies` | Acceptable pattern, longer; no precedent in our slug set |
| `/construction` | Vague (construction what?); invites non-buyers |
| `/construction-dust-monitoring` | Impersonates the monitoring service; supplier-owned search term |
| `/verification`, `/audit` | Accredited-process connotations (ISO / environmental auditor); overclaim risk |
| `/pilot` | Names a step, not the audience; collides with miner-pilot language |

## Sources

[1] AeroLeads Books, B2B landing pages for ads/email/outbound (role/industry/use-case URL patterns): https://aeroleadsmail.com/marketing/conversion/landing-pages
[2] Rankmeter, URL structure for landing pages (short lowercase hyphenated path naming the offer, same domain, parameters in query string): https://rankmeter.ai/blog/what-is-the-best-way-to-structure-urls-for-ppc-landing-pages-for-seo
[3] Air Dust Odour, Construction Dust Monitoring UK (service naming, IAQM/planning-condition framing): https://airdustodour.co.uk/construction-dust-monitoring.html
[4] Sysco Environmental, Construction Boundary Dust Monitoring (Section 61 framing): https://sysco-env.co.uk/construction-boundary-monitoring/construction-boundary-dust-monitoring
[5] thinkstep-anz, Verify? Validate? Assure? (ISO 14064-3 verification as the exacting formal process): https://www.thinkstep-anz.com/resrc/blogs/verify-validate-assure
[6] EPA Victoria, environmental auditor guidelines for conducting verifications (accredited-auditor meaning): https://epa.vic.gov.au
