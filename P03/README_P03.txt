P03 - Erdos #132 worker - how to run (Windows, Anaconda Prompt)
=================================================================
AI-generated (Claude, Anthropic). Not reviewed by a human yet.

FILES (put all of them in the P03 folder; nothing else is needed)
  p03_core.py          shared code: patterns, equations, our Groebner engine with
                       proof recording, the Windows-safe worker pool
  p03_cert_check.py    the INDEPENDENT checker of kill certificates (plain Python,
                       does not use python-flint or p03_core)
  p03_n5_certified.py  T1: levels 4 and 5, kills only with a checked certificate
  p03_gen6.py          T2: all 6-point candidates (expected 537,230)
  p03_bench6.py        T3: engine benchmark on 200 (+1000) level-6 systems

WHAT EACH SCRIPT DOES (plain words)
  p03_n5_certified.py  Lists all colour patterns of 4 and 5 points and tests each
      one: "can these distances live in the plane, even with complex numbers?"
      A pattern is thrown away only when the program also writes a short algebraic
      proof (a certificate) AND the separate checker confirms that proof. Expected:
      24 survive at 4 points, 922 at 5 points (the published numbers).
  p03_gen6.py  Builds all 6-point patterns whose 5-point parts all survived.
      Expected 537,230 (the published number). Several cross-checks.
  p03_bench6.py  Times two ways of testing 6-point patterns, on a fixed random
      sample, and estimates how long ALL 537,230 would take on this PC.
      This number decides whether we go on (gate G1: at most 48 hours).

COMMANDS (copy line by line into the Anaconda Prompt)
  conda activate c7
  cd /d "C:\Users\bakea\Desktop\big money problems\Erdős 132\P03"
  python -c "import sys, flint; print(sys.version); print(flint.__version__)"
  python p03_n5_certified.py
  python p03_gen6.py
  python p03_bench6.py

  If the "cd" line complains about the letter "ő", use these three lines instead:
  cd /d "%USERPROFILE%\Desktop\big money problems"
  cd Erd*
  cd P03

  The scripts must be run in this order (each one uses the output of the one
  before). Each one ends with a line RESULT: PASS or RESULT: FAIL <reason>.

EXPECTED RUNTIME on an 8-thread PC (estimate; the sandbox is about 2x faster per
thread than your PC was in P02)
  p03_n5_certified.py   about 5-10 minutes
  p03_gen6.py           about 1-3 minutes
  p03_bench6.py         about 12-25 minutes (5 of them: choosing 7-point samples)
  Total about 20-40 minutes. Memory: at most about 7 GB (option --ram-gb).
  Seeing "hard_mem" for some E1 systems in p03_bench6 is expected: flint's own
  engine sometimes needs more than 1 GB per system, and the RAM budget stops it.
  If a log says "peak memory -1 MB", the memory measurement did not work on
  Windows; please report it (the results are still valid).
  The scripts run at low priority, so you can keep using the PC (it will be
  slower). Do not let the PC go to sleep while they run.

IF SOMETHING GOES WRONG
  - Interrupted (crash, reboot, Ctrl+C)? Just run the same command again: the
    scripts continue where they stopped (p03_n5_results.jsonl,
    gen6_chunks\, p03_bench6_results.jsonl keep the finished work).
  - To start a script from zero: delete its results file / folder, or for
    p03_n5_certified.py use: python p03_n5_certified.py --fresh
  - "No module named flint": you are not in the c7 environment
    (run: conda activate c7).

WHAT TO SEND BACK TO THE ORCHESTRATOR
  The three log files (they are written next to the scripts):
    p03_n5_certified.log, p03_gen6.log, p03_bench6.log
  and the small hash files: L5.txt.sha256, C6.txt.gz.sha256, certs_n5.jsonl.gz.sha256
  Please also tell: the CPU model (Settings > System > About > Processor) and
  the free space on the disk (needed for the certificates of the long run).
  The big files (C6.txt.gz, certs_*.gz) stay on your PC for P04.
