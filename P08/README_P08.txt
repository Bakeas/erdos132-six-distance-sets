P08 - the paper, the variant systems of the 13-gon, and the public archive
==========================================================================

AI-generated (Claude, Anthropic), 3 Dec 2026, for the worker prompt P08. Not reviewed by a human.

WHERE TO EXTRACT
  Extract P08_package.zip into
      C:\Users\bakea\Desktop\big money problems\Erdos 132\
  It creates the folder P08\ next to P03 ... P07. Nothing in P03 ... P07 is changed by anything here.

WHAT IS IN P08\
  paper\erdos132_six_distance_replication.tex   the paper (LaTeX, amsart, A4; bibliography inside)
  paper\erdos132_six_distance_replication.pdf   the compiled paper (13 pages)
  variant_test\p08_variants.py                  Task A: the R13 system and its variants (exact)
  variant_test\reference_p08_variants_sandbox.log          the sandbox run (RESULT: PASS)
  variant_test\reference_p08_variants_results_sandbox.json the sandbox results (JSON)
  p08_make_archive.py                           Task D: builds ..\release\ (read-only on P03 ... P07)
  orchestrator_checks\*.py                      the orchestrator's check scripts (copied into the archive)
  reference_logs\                               sandbox tests of p08_make_archive.py (see P08_report.md)
  P08_report.md                                 the report (Task A, the paper's claims, Task C, sizes, doubts)
  SHA256SUMS.txt                                hashes of all these files (p08_make_archive.py checks them)

WHAT TO RUN (Anaconda Prompt), in this order
---------------------------------------------
Step 1 - Task A on the PC (optional but recommended; its log goes into the archive)

    conda activate c7
    cd /d "C:\Users\bakea\Desktop\big money problems\Erdos 132\P08\variant_test"
    python p08_variants.py

  What it does: builds 10 polynomial systems for the 13-gon pattern (our full system, principal minors,
  Cayley-Menger determinants, the circle condition, other base points), computes their complex solutions
  exactly (python-flint), and tests whether any solution has v^2 - v + 1 = 0. Second check: the 13-gon
  written exactly in Q(2cos(2pi/13)) (pure Python) and sympy Groebner bases of subsets.
  It reads ..\..\P06b\controls13.txt (only to check that the pattern is the one of L13).
  Writes p08_variants.log and p08_variants_results.json in the same folder.
  Expected: 42 checks, the last line RESULT: PASS. "NO tested variant has a solution with v^2 - v + 1 = 0".
  Runtime: about 5-12 minutes (11.3 min in the 2-core sandbox). RAM below 1 GB.

Step 2 - build the archive (Task D)

    conda activate c7
    cd /d "C:\Users\bakea\Desktop\big money problems\Erdos 132\P08"
    python p08_make_archive.py

  What it does: reads P07\manifest\manifest.tsv (and checks its hash 3ad27d14...f0fe), selects the files for
  the public repository (code p0*.py, pattern lists and labels with their hash files, logs, summaries,
  reports, the manifest, the three leaf certificates, the small self-test certificates, the paper, the
  orchestrator's scripts, the P08 files), checks every file against manifest.tsv BEFORE and AFTER copying,
  and writes:
      ..\release\erdos132-six-distance-sets\     the repository folder (README.md, LICENSE, LICENSE-DATA.md,
                                                 CITATION.cff, SHA256SUMS.txt, paper\, P03\ ... P08\, ...)
      ..\release\certificates_plan.md            how to archive the ~56 GB of certificates (not copied)
      ..\release\certificates_hashes\*.tsv       the hash list of every certificate folder
      ..\release\p08_make_archive.log
  It never writes into P03 ... P08 and never uploads anything.
  Expected: last line RESULT: PASS; the log prints the size of the release folder: about 1,050 files and
  about 23 MB in the repository folder. Runtime: about 1 minute.
  If it says HASH MISMATCH or SIZE MISMATCH for a file, a file changed after the manifest was made
  (2-3 Dec); stop and send the log.

  Optional: a plan with smaller parts (for example 5 GB per zip):
    python p08_make_archive.py --plan-only --part-gb 5

WHAT TO SEND BACK (to the orchestrator)
  P08\variant_test\p08_variants.log
  release\p08_make_archive.log
  release\certificates_plan.md
  and the RETURN PACKAGE at the end of P08_report.md.

DO NOT publish anything yet: the orchestrator reviews the paper and the archive first.
Before the Zenodo upload, check Zenodo's current size limits; after it, put the DOI into the paper (the line
"% DOI: add after the Zenodo upload" in the bibliography) and into CITATION.cff.
