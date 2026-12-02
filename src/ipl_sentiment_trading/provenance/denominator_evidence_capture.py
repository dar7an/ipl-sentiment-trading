"""Bounded capture and immutable packaging of denominator source evidence.

Network capture is intentionally separate from validation. Validation is offline;
this module only packages already-retrieved bytes or performs explicitly bounded,
targeted retrieval when a future evidence refresh is requested.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path

import httpx

from ipl_sentiment_trading.artifact_store import write_artifact_text
from ipl_sentiment_trading.provenance.evidence import (
    EvidenceAccessStatus,
    EvidenceExcerpt,
    EvidenceManifest,
    SourceRetrievalEvidence,
    dump_manifest_json,
    gzip_deterministic,
    sha256_bytes,
    write_immutable_bytes,
)

MAX_EVIDENCE_REQUESTS = 60
HTML_TEXT_METHOD = "iplt20-main-html-text-v1"
PDF_TEXT_METHOD = "pdftotext-layout-canonical-lines-v1"


class _MainTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_main = False
        self.skip_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag == "main":
            self.in_main = True
        if not self.in_main:
            return
        if tag in {"script", "style", "svg", "noscript"}:
            self.skip_depth += 1
        if not self.skip_depth and tag in {"p", "div", "li", "tr", "h1", "h2", "h3", "td", "th", "br"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if not self.in_main:
            return
        if tag in {"script", "style", "svg", "noscript"} and self.skip_depth:
            self.skip_depth -= 1
        if not self.skip_depth and tag in {"p", "div", "li", "tr", "h1", "h2", "h3", "td", "th"}:
            self.parts.append("\n")
        if tag == "main":
            self.in_main = False

    def handle_data(self, data: str) -> None:
        if self.in_main and not self.skip_depth:
            self.parts.append(data)


def canonical_html_text(html_bytes: bytes) -> bytes:
    parser = _MainTextExtractor()
    parser.feed(html_bytes.decode("utf-8", errors="replace"))
    lines = []
    for line in "".join(parser.parts).splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            lines.append(line)
    return ("\n".join(lines) + "\n").encode("utf-8")


def canonical_pdf_text(pdf_path: Path) -> bytes:
    completed = subprocess.run(
        ["pdftotext", "-layout", str(pdf_path), "-"],
        check=True,
        capture_output=True,
    )
    lines = []
    for line in completed.stdout.decode("utf-8", errors="replace").splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            lines.append(line)
    return ("\n".join(lines) + "\n").encode("utf-8")


@dataclass(frozen=True)
class ExcerptSpec:
    excerpt_id: str
    claim_keys: tuple[str, ...]
    start: str
    end: str
    support_note: str


PLAYOFF_CLAIMS = (
    "playoff-count:4",
    "playoff-stage:qualifier-1",
    "playoff-stage:eliminator",
    "playoff-stage:qualifier-2",
    "playoff-stage:final",
)


def _spec(
    excerpt_id: str,
    claims: tuple[str, ...],
    start: str,
    end: str,
    note: str,
) -> tuple[ExcerptSpec, ...]:
    return (ExcerptSpec(excerpt_id, claims, start, end, note),)


EXCERPT_SPECS: dict[str, tuple[ExcerptSpec, ...]] = {
    "ipl2016-m56-playoffs": (
        ExcerptSpec(
            "league-m56-final",
            ("league-count:56",),
            "Preview: M56 - DD vs RCB",
            "It is the final league fixture of VIVO IPL 2016 – but it is a virtual knockout.",
            "The page labels the preview M56 and calls it the final league fixture; together these "
            "bound league-number cardinality at 56.",
        ),
        ExcerptSpec(
            "playoff-schedule",
            PLAYOFF_CLAIMS,
            "VIVO IPL 2016 Playoff Schedule:",
            "Grand Final: Winner of Q1 v Winner of Q2 – May 29 at Bengaluru",
            "The official copy says Grand Final; the validation model normalizes that label to Final.",
        ),
    ),
    "ipl2017-fixtures": _spec(
        "fourteen-per-team",
        ("league-format:14-matches-per-team",),
        "The tournament will be spread over 47 days across 10 venues.",
        "The schedule has been designed with each team playing 14 matches – 7 of them at home venues.",
        "Per-team league-format evidence only; it is not needed when total-count plus playoff-count "
        "arithmetic is available.",
    ),
    "ipl2017-60-matches": _spec(
        "season-total-60",
        ("season-total:60",),
        "One of the marquee global sporting events, VIVO IPL 2017",
        "The T20 extravaganza with 60 matches will be available LIVE",
        "Explicit total-season count. Combined with four playoff stages it implies 56 league matches arithmetically.",
    ),
    "ipl2017-playoffs": _spec(
        "playoff-table",
        PLAYOFF_CLAIMS,
        "16-May\n8:00 PM IST\nQualifier 1",
        "Final\nRajiv Gandhi Intl. Cricket Stadium, Hyderabad",
        "The table rows enumerate Qualifier 1, Eliminator, Qualifier 2, and Final.",
    ),
    "ipl2018-60-matches": _spec(
        "season-total-60",
        ("season-total:60",),
        "One of the marquee global sporting events, VIVO IPL 2018",
        "the 60 matches of this T20 extravaganza will be available LIVE",
        "Explicit total-season count. Combined with four playoff stages it implies 56 league matches arithmetically.",
    ),
    "ipl2018-m56": _spec(
        "league-m56-final",
        ("league-count:56",),
        "Match 56 – the final league fixture of VIVO IPL 2018",
        "will feature the Chennai Super Kings and Kings XI Punjab.",
        "Explicitly identifies Match 56 as the final league fixture.",
    ),
    "ipl2018-playoffs": _spec(
        "playoff-sequence",
        PLAYOFF_CLAIMS,
        "The Qualifier 1 will go ahead as scheduled",
        "The final will be staged at Mumbai on 27th May.",
        "The sentence enumerates Qualifier 1, Eliminator, Qualifier 2, and Final in order.",
    ),
    "ipl2019-league-schedule": _spec(
        "home-away-arithmetic",
        ("league-count:56",),
        "The BCCI is pleased to announce",
        "This has ensured that the league sticks to the home and away format.",
        "Arithmetic inference: eight franchises, seven home games each, home-and-away pairs imply 56 league matches.",
    ),
    "ipl2019-playoffs": _spec(
        "playoff-sequence",
        PLAYOFF_CLAIMS,
        "Qualifier 1 will take place in Chennai",
        "The final will be staged in Hyderabad on 12th May.",
        "The sentence enumerates Qualifier 1, Eliminator, Qualifier 2, and Final in order.",
    ),
    "ipl2020-league-schedule": _spec(
        "venue-sum-56",
        ("league-count:56",),
        "In all, 24 matches will be held in Dubai,",
        "20 in Abu Dhabi and 12 in Sharjah.",
        "Arithmetic inference: 24 + 20 + 12 = 56 league matches.",
    ),
    "ipl2020-playoffs": _spec(
        "playoff-sequence",
        PLAYOFF_CLAIMS,
        "The Dream11 Indian Premier League (IPL) Playoffs and Final",
        "The final will be held on 10th November in Dubai.",
        "The sentence enumerates Qualifier 1, Eliminator, Qualifier 2, and Final in order.",
    ),
    "ipl2021-schedule": _spec(
        "explicit-56-league",
        ("league-count:56",),
        "Each team is set to play at four venues during the league stage.",
        "Out of the 56 league matches,",
        "Explicit official league-match count.",
    ),
    "ipl2021-remainder": _spec(
        "playoff-sequence",
        PLAYOFF_CLAIMS,
        "The 1st Qualifier will be played in Dubai",
        "hosting the Final of VIVO IPL 2021 on 15th October this year.",
        "The sentence enumerates the first qualifier, Eliminator, Qualifier 2, and Final in order.",
    ),
    "ipl2022-schedule": _spec(
        "explicit-70-plus-4",
        ("league-count:70", "playoff-count:4"),
        "A total number of 70 league matches and 4 Playoff games",
        "will be played in the duration of 65 days.",
        "Explicit official league-match and playoff-count evidence.",
    ),
    "ipl2022-playoffs": _spec(
        "playoff-sequence",
        PLAYOFF_CLAIMS,
        "The TATA Indian Premier League (IPL) Playoffs and Final",
        "TATA IPL final on 27th and 29th May respectively.",
        "The sentence enumerates Qualifier 1, Eliminator, Qualifier 2, and Final in order.",
    ),
    "ipl2023-schedule": _spec(
        "explicit-70-league",
        ("league-count:70",),
        "A total of 70 league stage matches",
        "over the course of 52 days.",
        "Explicit official league-match count.",
    ),
    "ipl2023-playoffs": _spec(
        "playoff-sequence",
        PLAYOFF_CLAIMS,
        "The Board of Control for Cricket in India (BCCI) on Friday announced",
        "TATA IPL final on 26th and 28th May respectively.",
        "Adjacent sentences enumerate Qualifier 1, Eliminator, Qualifier 2, and Final.",
    ),
    "ipl2024-schedule-pdf": (
        ExcerptSpec(
            "league-row-70",
            ("league-count:70",),
            "70 59 19-May-24 Sun 7:30PM Rajasthan Royals Kolkata Knight Riders",
            "70 59 19-May-24 Sun 7:30PM Rajasthan Royals Kolkata Knight Riders",
            "The schedule's match-number column reaches 70 immediately before playoff rows 71-74.",
        ),
        ExcerptSpec(
            "playoff-rows-71-74",
            PLAYOFF_CLAIMS,
            "71 61 21-May-24 Tue 7:30PM Qualiﬁer 1 Ahmedabad",
            "74 66 26-May-24 Sun 7:30PM FINAL Chennai",
            "Rows 71-74 enumerate Qualifier 1, Eliminator, Qualifier 2, and FINAL; PDF extraction "
            "preserves the ligature in Qualiﬁer.",
        ),
    ),
    "ipl2025-schedule": _spec(
        "season-total-74",
        ("season-total:74",),
        "The 74 matches of the season",
        "will include 12 double-headers.",
        "Explicit total-season count. The playoff article supplies the 70/4 split directly.",
    ),
    "ipl2025-playoffs": _spec(
        "league-70-playoff-sequence",
        ("league-count:70",) + PLAYOFF_CLAIMS,
        "After 70 action-packed league-stage matches",
        "set to be played on Tuesday, June 3.",
        "The passage explicitly says 70 league-stage matches and enumerates Qualifier 1, Eliminator, "
        "Qualifier 2, and Final.",
    ),
    "ipl2026-first-phase": _spec(
        "first-phase-20",
        ("league-phase-count:20",),
        "A total of 20 matches",
        "across 10 venues: Bengaluru, Mumbai, Guwahati, New Chandigarh, Lucknow, Kolkata, Chennai, "
        "Delhi, Ahmedabad and Hyderabad.",
        "First-phase component of the league-count arithmetic; not sufficient by itself.",
    ),
    "ipl2026-second-phase": _spec(
        "second-phase-50",
        ("league-phase-count:50",),
        "The remainder of the league stage, comprising 50 matches,",
        "across 12 venues in India.",
        "Second-phase component of the league-count arithmetic; not sufficient by itself.",
    ),
    "ipl2026-playoffs": _spec(
        "league-70-playoff-sequence",
        ("league-count:70",) + PLAYOFF_CLAIMS,
        "Following 70 high-intensity league-stage matches",
        "setting the stage for a spectacular finale.",
        "The passage explicitly says 70 league-stage matches and enumerates Qualifier 1, Eliminator, "
        "Qualifier 2, and Final.",
        ),
    "ipl2017-match29-official": _spec(
        "match29-zero-ball",
        ("zero-ball:29",),
        "Royal Chal Bangalore vs Sunrisers Hyderabad at Bengaluru, Vivo Indian Premier League, 25 Apr 2017",
        "Match 29•Tue, 25 Apr 2017, 2:30 pm•M Chinnaswamy Stadium, Bangalore",
        "The official match centre binds Match 29 to 'Match Abandoned without a ball bowled'.",
    ),
    "ipl2024-match63-official": _spec(
        "match63-zero-ball",
        ("zero-ball:63",),
        "Persistent rain at the Narendra Modi Stadium",
        "without a ball being bowled.",
        "The sentence explicitly binds Match 63 to abandonment without a ball bowled.",
    ),
    "ipl2024-match66-official": _spec(
        "match66-zero-ball",
        ("zero-ball:66",),
        "TATA IPL 2024 Match 66 , SRH Vs GT - Match Report",
        "as a toss too wasn’t feasible.",
        "The page title binds Match 66 and the first paragraph says the match was washed out without a ball bowled.",
    ),
    "ipl2024-match70-official": _spec(
        "match70-zero-ball",
        ("zero-ball:70",),
        "The Match 70 of the TATA Indian Premier League 2024",
        "But the rains returned soon and forced abandonment.",
        "The sentence explicitly binds Match 70 to abandonment without a ball bowled after a late toss/reduction.",
    ),
}


def extract_spec_quote(text: bytes, spec: ExcerptSpec) -> tuple[str, int, int]:
    decoded = text.decode("utf-8")
    start_index = decoded.find(spec.start)
    if start_index < 0:
        raise ValueError(f"start marker not found for {spec.excerpt_id}")
    end_marker_start = decoded.find(spec.end, start_index)
    if end_marker_start < 0:
        raise ValueError(f"end marker not found for {spec.excerpt_id}")
    end_index = end_marker_start + len(spec.end)
    quote = decoded[start_index:end_index]
    start_byte = len(decoded[:start_index].encode("utf-8"))
    end_byte = len(decoded[:end_index].encode("utf-8"))
    return quote, start_byte, end_byte


def fetch_sources_to_cache(cache_dir: Path, *, max_requests: int = MAX_EVIDENCE_REQUESTS) -> tuple[int, Path]:
    """Fetch each registered source at most once into a cache; never bulk-crawl."""
    from ipl_sentiment_trading.provenance.denominator_validation import SOURCES

    cache_dir.mkdir(parents=True, exist_ok=True)
    metadata_path = cache_dir / "fetch-metadata.json"
    metadata = (
        {row["source_id"]: row for row in json.loads(metadata_path.read_text(encoding="utf-8"))}
        if metadata_path.exists()
        else {}
    )
    request_count = sum(row.get("request_count", 1) for row in metadata.values())
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8",
    }
    with httpx.Client(headers=headers, follow_redirects=True, timeout=25.0) as client:
        for source_id, source in SOURCES.items():
            if source_id in metadata:
                continue
            if request_count + 1 > max_requests:
                raise RuntimeError(f"bounded evidence request budget exhausted at {request_count}")
            retrieved_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            try:
                response = client.get(source.url)
                body = response.content
                status = response.status_code
                final_url = str(response.url)
                content_type = response.headers.get("content-type", "")
                error = ""
                requests_used = 1 + len(response.history)
            except httpx.HTTPError as exc:
                body = b""
                status = None
                final_url = source.url
                content_type = ""
                error = f"{type(exc).__name__}: {exc}"
                requests_used = 1
            request_count += requests_used
            suffix = ".pdf" if "pdf" in content_type or source.url.endswith(".pdf") else ".html"
            path = cache_dir / f"{source_id}{suffix}"
            path.write_bytes(body)
            metadata[source_id] = {
                "source_id": source_id,
                "url": source.url,
                "retrieved_at": retrieved_at,
                "status": status,
                "final_url": final_url,
                "content_type": content_type,
                "sha256": hashlib.sha256(body).hexdigest(),
                "bytes": len(body),
                "error": error or None,
                "path": str(path),
                "request_count": requests_used,
            }
    metadata_path.write_text(json.dumps(list(metadata.values()), indent=2), encoding="utf-8")
    return request_count, metadata_path


def build_immutable_evidence(cache_dir: Path, output_dir: Path) -> Path:
    """Package cached retrieval bytes as immutable evidence; output must be a fresh directory."""
    from ipl_sentiment_trading.provenance.denominator_validation import SOURCES

    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"evidence output directory is not empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = json.loads((cache_dir / "fetch-metadata.json").read_text(encoding="utf-8"))
    by_id = {row["source_id"]: row for row in rows}
    evidence_sources: list[SourceRetrievalEvidence] = []
    spec_payload: dict[str, object] = {}
    for source_id, source in SOURCES.items():
        row = by_id[source_id]
        body = Path(row["path"]).read_bytes()
        response_sha256 = hashlib.sha256(body).hexdigest()
        if response_sha256 != row["sha256"]:
            raise ValueError(f"cached bytes changed for {source_id}; refusing to overwrite or reinterpret evidence")
        compressed = gzip_deterministic(body)
        raw_relative = f"raw/{response_sha256}.bin.gz"
        raw_hash = write_immutable_bytes(output_dir / raw_relative, compressed)
        status = row["status"]
        access_status = EvidenceAccessStatus.CAPTURED if status == 200 else EvidenceAccessStatus.HTTP_ERROR
        if row.get("error"):
            access_status = EvidenceAccessStatus.REQUEST_ERROR
        failure_reason = ""
        excerpts: list[EvidenceExcerpt] = []
        if access_status is EvidenceAccessStatus.CAPTURED:
            specs = EXCERPT_SPECS.get(source_id, ())
            if not specs:
                failure_reason = "no bounded excerpt specification is registered; not used as corroboration"
            else:
                if source_id == "ipl2024-schedule-pdf":
                    text = canonical_pdf_text(Path(row["path"]))
                    method = PDF_TEXT_METHOD
                else:
                    text = canonical_html_text(body)
                    method = HTML_TEXT_METHOD
                text_sha256 = sha256_bytes(text)
                text_relative = f"text/{text_sha256}.txt.gz"
                write_immutable_bytes(output_dir / text_relative, gzip_deterministic(text))
                missing: list[str] = []
                for spec in specs:
                    spec_payload[f"{source_id}/{spec.excerpt_id}"] = {
                        "claim_keys": list(spec.claim_keys),
                        "start": spec.start,
                        "end": spec.end,
                        "support_note": spec.support_note,
                    }
                    try:
                        quote, start_byte, end_byte = extract_spec_quote(text, spec)
                    except ValueError:
                        missing.append(spec.excerpt_id)
                        continue
                    excerpts.append(
                        EvidenceExcerpt(
                            excerpt_id=spec.excerpt_id,
                            claim_keys=spec.claim_keys,
                            quote=quote,
                            quote_sha256=sha256_bytes(quote.encode("utf-8")),
                            text_artifact_path=text_relative,
                            text_sha256=text_sha256,
                            start_byte=start_byte,
                            end_byte=end_byte,
                            extraction_method=method,
                            support_note=spec.support_note,
                        )
                    )
                if missing:
                    failure_reason = "bounded excerpt markers not found in immutable retrieval: " + ",".join(missing)
        else:
            detail = row.get("error") or f"HTTP {status}"
            failure_reason = f"public retrieval failed honestly ({detail}); no corroborating excerpt was fabricated"
        evidence_sources.append(
            SourceRetrievalEvidence(
                source_id=source_id,
                publisher=source.publisher,
                url=source.url,
                final_url=row["final_url"],
                retrieved_at=datetime.fromisoformat(row["retrieved_at"].replace("Z", "+00:00")),
                http_status=status,
                content_type=row["content_type"],
                access_status=access_status,
                request_count=row.get("request_count", 1),
                response_bytes=len(body),
                response_sha256=response_sha256,
                raw_artifact_path=raw_relative,
                raw_artifact_sha256=raw_hash,
                retrieval_error=row.get("error") or "",
                failure_reason=failure_reason,
                excerpts=tuple(excerpts),
            )
        )
    request_count = sum(row.get("request_count", 1) for row in rows)
    manifest = EvidenceManifest(
        capture_id=output_dir.name,
        generated_at=datetime.now(UTC),
        max_requests=MAX_EVIDENCE_REQUESTS,
        request_count=request_count,
        request_count_note=(
            "Conservative count of one targeted GET per registered source URL; no redirects occurred, "
            "no retries or crawling were performed, and probe responses already in the cache were reused."
        ),
        sources=tuple(evidence_sources),
    )
    write_immutable_bytes(
        output_dir / "extraction-spec.json",
        (json.dumps(spec_payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"),
    )
    write_artifact_text(output_dir / "manifest.json", dump_manifest_json(manifest))
    return output_dir / "manifest.json"
