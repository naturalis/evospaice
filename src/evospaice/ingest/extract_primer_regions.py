"""Extract primer sub-regions from reference FASTA databases (BOLD, UNITE, etc.).

Overview
--------
Searches each sequence for a forward primer binding site using degenerate
IUPAC regex matching, then extracts the region downstream of it.  An optional
reverse primer is searched after the forward match and used as the right
boundary when found; otherwise the sequence is extracted to its end.

Supported marker groups
-----------------------
ITS2 (UNITE)
    Five ITS3ngs primer variants (template-binding portions only; the 5' NGS
    tag CTAGACTCGTC is absent from reference sequences and must not be used):

        its2_ngs1  ATCGATGAAGAACGCAG  → ITS2 → (ITS4ngs boundary if present)
        its2_ngs2  AACGATGAAGAACGCAG
        its2_ngs3  ACCGATGAAGAACGCAG
        its2_ngs4  ATCGATGAAGAACGTAG
        its2_ngs5  ATCGATGAAGAACGTGG

    Reverse primer (optional right boundary):
        ITS4ngs    TCCTSCGCTTATTGATATGC  (S = [GC], self-complementary)
        RC used:   GCATATCAATAAGCGSAGGA

    Expected ITS2 length: 150–500 bp (fungi typically ~200–400 bp).

ITS1 (UNITE)
    Extracted from position 0 to the ITS3 binding-site boundary (5.8S/ITS2
    junction).  Forward primer field is empty (start of sequence).

COI (BOLD)
    Folmer amplicons (LCO1490–HCO2198, ~658 bp) with primer sites trimmed.
    Sub-region primers target internal positions:

        Folmer:    |--- LCO1490 ----------------------- HCO2198 ---|  (~658 bp)
        Zeale:     |-- ~pos 0–157 --|
        Elbrecht:            |--- ~pos 217–637 ---|
        Leray:                          |--- ~pos 319–632 ---|

    Use --marker-filter COI-5P to restrict BOLD input to COI-5P records.

Deduplication (--merge-output)
--------------------------------
When multiple primer variants match the same record, only the LONGEST crop
is written.  This ensures each header ID appears exactly once in the output.

Primer group aliases (--primers)
---------------------------------
    its2   →  its2_ngs1, its2_ngs2, its2_ngs3, its2_ngs4, its2_ngs5
    its    →  its1 + all its2 variants
    coi    →  leray, elbrecht, zeale
    all    →  every defined primer

Usage examples
--------------
    # UNITE ITS2 — merged deduplicated output
    python extract_primer_regions.py \\
        --fasta UNITE/latest-fungi/UNITE_public_19.02.2025.fasta \\
        --primers its2 \\
        --merge-output UNITE/cropped/UNITE_public_19.02.2025_its2.fasta

    # UNITE ITS2 — one file per primer variant
    python extract_primer_regions.py \\
        --fasta UNITE/latest-fungi/UNITE_public_19.02.2025.fasta \\
        --primers its2 \\
        --output-dir UNITE/cropped

    # BOLD COI sub-regions — marker filter + include primer sites
    python extract_primer_regions.py \\
        --fasta BOLD/latest/BOLD_Public.27-Mar-2026.fasta \\
        --primers coi \\
        --marker-filter COI-5P \\
        --merge-output BOLD/cropped/BOLD_coi.fasta \\
        --include-primers
"""

from __future__ import annotations

import argparse
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path

__version__ = "0.2.0"

logger = logging.getLogger(__name__)

# IUPAC degenerate base codes → regex character classes
IUPAC_MAP = {
    "A": "A", "C": "C", "G": "G", "T": "T",
    "R": "[AG]", "Y": "[CT]", "S": "[GC]", "W": "[AT]",
    "K": "[GT]", "M": "[AC]", "B": "[CGT]", "D": "[AGT]",
    "H": "[ACT]", "V": "[ACG]", "N": "[ACGT]", "I": "[ACGT]",
}


@dataclass
class PrimerRegion:
    name: str
    forward: str          # Forward primer (degenerate IUPAC); empty string = start of sequence
    expected_min: int     # Minimum expected amplicon length
    expected_max: int     # Maximum expected amplicon length
    trim_to_end: bool     # True = extract from fwd match to end of sequence
    reverse: str = ""     # Reverse primer (degenerate IUPAC); used when trim_to_end=False


# Shared reverse primer for all ITS3ngs variants (template-binding only).
# Used as an optional right boundary; the ITS4 site is trimmed in most UNITE sequences.
_ITS4NGS = "TCCTSCGCTTATTGATATGC"

PRIMER_REGIONS: dict[str, PrimerRegion] = {
    # --- CO1 (BOLD) ---
    "leray": PrimerRegion(
        name="leray",
        forward="GGWACWGGWTGAACWGTWTAYCCYCC",
        expected_min=280, expected_max=400,
        trim_to_end=True,
    ),
    "elbrecht": PrimerRegion(
        name="elbrecht_BF2_BR2",
        forward="GCHCCHGAYATRGCHTTYCC",
        expected_min=380, expected_max=500,
        trim_to_end=True,
    ),
    "zeale": PrimerRegion(
        name="zeale",
        forward="AGATATTGGAACWTTATATTTTATTTTTGG",
        expected_min=130, expected_max=200,
        trim_to_end=False,
        reverse="WACTAATCAATTWCCAAATCCTCC",
    ),
    # --- ITS (UNITE) ---
    "its1": PrimerRegion(
        name="its1",
        forward="",  # UNITE sequences start near ITS1F; extract from position 0
        expected_min=150, expected_max=400,
        trim_to_end=False,
        reverse="GCTGCGTTCTTCATCGATGC",  # ITS3 binding-site boundary (5.8S/ITS2 junction)
    ),
    # ITS2 region -- one entry per ITS3ngs primer variant (template-binding portions
    # only; the 5' tag CTAGACTCGTC is never present in reference sequences).
    "its2_ngs1": PrimerRegion(
        name="its2_ngs1",
        forward="ATCGATGAAGAACGCAG",  # ITS3ngs1
        expected_min=150, expected_max=500,
        trim_to_end=True,
        reverse=_ITS4NGS,
    ),
    "its2_ngs2": PrimerRegion(
        name="its2_ngs2",
        forward="AACGATGAAGAACGCAG",  # ITS3ngs2
        expected_min=150, expected_max=500,
        trim_to_end=True,
        reverse=_ITS4NGS,
    ),
    "its2_ngs3": PrimerRegion(
        name="its2_ngs3",
        forward="ACCGATGAAGAACGCAG",  # ITS3ngs3
        expected_min=150, expected_max=500,
        trim_to_end=True,
        reverse=_ITS4NGS,
    ),
    "its2_ngs4": PrimerRegion(
        name="its2_ngs4",
        forward="ATCGATGAAGAACGTAG",  # ITS3ngs4
        expected_min=150, expected_max=500,
        trim_to_end=True,
        reverse=_ITS4NGS,
    ),
    "its2_ngs5": PrimerRegion(
        name="its2_ngs5",
        forward="ATCGATGAAGAACGTGG",  # ITS3ngs5
        expected_min=150, expected_max=500,
        trim_to_end=True,
        reverse=_ITS4NGS,
    ),
}

ITS_PRIMERS  = {"its1", "its2_ngs1", "its2_ngs2", "its2_ngs3", "its2_ngs4", "its2_ngs5"}
ITS2_PRIMERS = {"its2_ngs1", "its2_ngs2", "its2_ngs3", "its2_ngs4", "its2_ngs5"}

# Named groups that can be passed to --primers as a shorthand.
PRIMER_GROUPS: dict[str, set[str]] = {
    "all":          set(PRIMER_REGIONS.keys()),
    "its":          ITS_PRIMERS,
    "its2":         ITS2_PRIMERS,
    "coi":          {"leray", "elbrecht", "zeale"},
}


def iupac_to_regex(primer: str) -> str:
    """Convert an IUPAC degenerate primer sequence to a regex pattern."""
    return "".join(IUPAC_MAP.get(base, base) for base in primer.upper())


def reverse_complement(seq: str) -> str:
    """Return the reverse complement of a DNA sequence.

    S=[GC] and W=[AT] are both self-complementary.  R<->Y, K<->M, B<->V, D<->H.
    """
    comp = str.maketrans("ACGTRYSWKMBDHVNacgtrysw kmbdhvn".replace(" ", ""),
                         "TGCAYRSWMKVHDBNtgcayrswmkvhdbn".replace(" ", ""))
    return seq.upper().translate(comp)[::-1]


def parse_fasta(path: Path) -> tuple[list[str], list[str]]:
    """Return (ids, sequences) from a FASTA file."""
    ids: list[str] = []
    seqs: list[str] = []
    parts: list[str] = []

    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            if line.startswith(">"):
                if parts:
                    seqs.append("".join(parts))
                    parts = []
                ids.append(line[1:])
            else:
                parts.append(line.upper())
        if parts:
            seqs.append("".join(parts))

    return ids, seqs


def extract_region(
    ids: list[str],
    seqs: list[str],
    region: PrimerRegion,
    include_primer: bool,
) -> tuple[list[str], list[str]]:
    """Extract amplicon sub-regions from sequences using primer sites."""
    fwd_pattern = (
        re.compile(iupac_to_regex(region.forward), re.IGNORECASE)
        if region.forward
        else None
    )

    # Reverse primer: RC is searched on the forward strand after the FP match.
    rev_pattern = None
    if region.reverse:
        rev_rc = reverse_complement(region.reverse)
        rev_pattern = re.compile(iupac_to_regex(rev_rc), re.IGNORECASE)

    out_ids: list[str] = []
    out_seqs: list[str] = []

    for seq_id, seq in zip(ids, seqs):
        if fwd_pattern:
            fwd_match = fwd_pattern.search(seq)
            if fwd_match is None:
                continue
            start = fwd_match.end() if not include_primer else fwd_match.start()
            search_pos = fwd_match.end()
        else:
            start = 0
            search_pos = 0

        if region.trim_to_end:
            # Try the reverse primer as an optional right boundary;
            # search only after the FP end to avoid false matches upstream.
            if rev_pattern is not None:
                rev_match = rev_pattern.search(seq, pos=search_pos)
                end = rev_match.start() if rev_match is not None else len(seq)
            else:
                end = len(seq)
            amplicon = seq[start:end]
        else:
            if rev_pattern is None:
                continue
            rev_match = rev_pattern.search(seq, pos=search_pos)
            if rev_match is None:
                continue
            end = rev_match.start() if not include_primer else rev_match.end()
            amplicon = seq[start:end]

        # Length sanity check
        if not (region.expected_min * 0.5 <= len(amplicon) <= region.expected_max * 1.5):
            continue

        out_ids.append(seq_id)
        out_seqs.append(amplicon)

    return out_ids, out_seqs


def write_fasta(path: Path, ids: list[str], seqs: list[str], line_width: int = 80) -> None:
    """Write sequences to a FASTA file."""
    with open(path, "w") as fh:
        for seq_id, seq in zip(ids, seqs):
            fh.write(f">{seq_id}\n")
            for i in range(0, len(seq), line_width):
                fh.write(seq[i : i + line_width] + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=f"Extract primer regions from FASTA sequences (v{__version__})",
    )
    parser.add_argument("--fasta", type=Path, required=True, help="Input FASTA file")
    parser.add_argument("--output-dir", type=Path, default=Path("./bold/primer_regions"))
    parser.add_argument(
        "--merge-output",
        type=Path,
        default=None,
        metavar="FILE",
        help="Write all primer results into a single FASTA file instead of one file per primer.",
    )
    parser.add_argument(
        "--primers",
        nargs="+",
        choices=list(PRIMER_REGIONS.keys()) + list(PRIMER_GROUPS.keys()),
        default=["all"],
        metavar="PRIMER",
        help=(
            "Which primer region(s) to extract. Individual primers: "
            + ", ".join(PRIMER_REGIONS.keys())
            + ". Group aliases: "
            + ", ".join(PRIMER_GROUPS.keys())
        ),
    )
    parser.add_argument(
        "--marker-filter",
        type=str,
        default="",
        help="Keep only sequences whose ID contains this string "
             "(empty string = no filter, default: no filter). "
             "Use 'COI-5P' for BOLD files.",
    )
    parser.add_argument(
        "--include-primers",
        action="store_true",
        help="Include primer binding sites in the output (default: trim them)",
    )
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)-8s %(message)s",
        datefmt="%H:%M:%S",
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)

    # When merging, buffer all results and deduplicate at the end
    # (keep the longest crop per header ID across all primer variants).
    merge_buffer: dict[str, tuple[str, str]] | None = None  # id -> (full_header, seq)
    if args.merge_output:
        args.merge_output.parent.mkdir(parents=True, exist_ok=True)
        merge_buffer = {}

    # Expand group aliases (e.g. "its2" -> {"its2_ngs1", ..., "its2_ngs5"}).
    expanded: list[str] = []
    for p in args.primers:
        if p in PRIMER_GROUPS:
            expanded.extend(sorted(PRIMER_GROUPS[p]))
        else:
            expanded.append(p)
    # Preserve order while deduplicating.
    seen: set[str] = set()
    unique = [k for k in expanded if not (k in seen or seen.add(k))]
    selected = [PRIMER_REGIONS[k] for k in unique]

    logger.info("extract_primer_regions v%s", __version__)
    ids, seqs = parse_fasta(args.fasta)
    logger.info("Loaded %d sequences from %s", len(ids), args.fasta)

    # Optional marker filter (e.g. COI-5P for BOLD, empty for UNITE)
    if args.marker_filter:
        mask = [args.marker_filter in sid for sid in ids]
        filtered_ids = [i for i, m in zip(ids, mask) if m]
        filtered_seqs = [s for s, m in zip(seqs, mask) if m]
        logger.info("Filtered to %d sequences matching '%s'", len(filtered_ids), args.marker_filter)
    else:
        filtered_ids, filtered_seqs = ids, seqs
        logger.info("No marker filter applied — using all %d sequences", len(filtered_ids))

    for region in selected:
        t0 = time.perf_counter()
        out_ids, out_seqs = extract_region(filtered_ids, filtered_seqs, region, args.include_primers)
        elapsed = time.perf_counter() - t0

        if out_seqs:
            lengths = [len(s) for s in out_seqs]
            logger.info(
                "[%s] Extracted %d/%d sequences (%.1f%%) in %.2fs — lengths: min=%d max=%d mean=%.0f",
                region.name,
                len(out_seqs),
                len(filtered_ids),
                len(out_seqs) / len(filtered_ids) * 100 if filtered_ids else 0,
                elapsed,
                min(lengths),
                max(lengths),
                sum(lengths) / len(lengths),
            )
        else:
            logger.warning("[%s] No amplicons found", region.name)
            continue

        stem = args.fasta.stem
        if merge_buffer is not None:
            updated = 0
            for full_header, seq in zip(out_ids, out_seqs):
                seq_id = full_header.split()[0]
                existing = merge_buffer.get(seq_id)
                if existing is None or len(seq) > len(existing[1]):
                    merge_buffer[seq_id] = (full_header, seq)
                    updated += 1
            logger.info("[%s] Buffered %d sequences (%d new/updated longest)",
                        region.name, len(out_ids), updated)
        else:
            out_path = args.output_dir / f"{stem}_{region.name}.fasta"
            write_fasta(out_path, out_ids, out_seqs)
            logger.info("[%s] Saved %s", region.name, out_path)

    if merge_buffer is not None:
        with open(args.merge_output, "w") as fh:
            for full_header, seq in merge_buffer.values():
                fh.write(f">{full_header}\n")
                for i in range(0, len(seq), 80):
                    fh.write(seq[i : i + 80] + "\n")
        logger.info("Merged output written to %s  (%d unique records)",
                    args.merge_output, len(merge_buffer))

    logger.info("Done")


if __name__ == "__main__":
    main()
