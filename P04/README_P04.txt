P04 - Erdos #132 worker - level-6 certified rank stage - how to run (Windows, Anaconda Prompt)
=========================================================================================
AI-generated (Claude, Anthropic). Not reviewed by a human yet.

>>> RIGHT NOW: RUN ONLY THE PILOT (step A). <<<
>>> The FULL run (step B) starts ONLY after the orchestrator says GO. <<<

WHERE THE FILES GO
  Unzip P04_package.zip into  ...\Erdos 132\P04   (next to the P03 folder):
  right-click the zip > "Extract All..." > choose that P04 folder.  Afterwards
  p04_rank6.py etc. must be DIRECTLY inside P04 (not in P04\P04_package\).
  The P03 folder must still contain C6.txt.gz, controls6.txt (and, for the
  projections, p03_bench6_results.jsonl). Nothing in P03 is changed.

FILES
  p04_rank6.py      the production run: all passes, pilot, status, resume
  p04_verify6.py    the INDEPENDENT re-check (pass 3). Uses only p03_cert_check.py
                    and plain Python - no python-flint, no engine code.
  p04_regen6.py     re-creates a certificate from a "recipe" (only needed for
                    storage policy S3; p04_verify6.py starts it by itself)
  p04_engine.py     helpers for p04_rank6 / p04_regen6 (hashes, worker pool, keep-awake)
  p04_hashes.py     T0: content hash vs file hash (plain Python; writes p04_hashes.log)
  p03_core.py, p03_cert_check.py   unchanged copies of the P03 engine and checker
  P04_report.md     the report (formulation audit, level-7 design note)
  reference_logs\   the logs of my own test run in the sandbox (Linux, 2 threads)
  sandbox_tests\    two small helpers I used for testing in the sandbox (you do
                    not need to run them)

WHAT p04_rank6.py DOES (plain words)
  It tests all 537,230 six-point colour patterns from P03. A pattern is thrown
  away ("killed") only with a written algebraic proof (a certificate) that the
  small separate checker accepts. Everything else is kept. Passes:
    0  the 341 exact planar control patterns (if one were killed, it stops at once)
    1  every pattern, at most 10 s each
    2  the few patterns pass 1 could not decide, at most 120 s each
    3  p04_verify6.py re-checks every certificate independently and rebuilds
       the kill list and L6; both must match exactly
    4  extra checks on the kept patterns (two more primes; Buchberger over Q)
  It runs at low priority, keeps the PC awake by itself (no need to change the
  power settings), and saves its work all the time: after a crash, Ctrl+C,
  power cut or reboot, run THE SAME COMMAND again and it continues.
  (Keep-awake only stops the automatic sleep. Choosing Sleep or Shut down by
  hand, closing a laptop lid, or a Windows Update restart still stops the run;
  then simply run the same command again.)

COMMANDS (copy line by line into the Anaconda Prompt)

  conda activate c7
  cd /d "C:\Users\bakea\Desktop\big money problems\Erdős 132\P04"

  If the "cd" line complains about the letter "ő", use these lines instead:
  cd /d "%USERPROFILE%\Desktop\big money problems"
  cd Erd*
  cd P04

  (A) NOW - the pilot (about 10-15 minutes):
      python p04_hashes.py --t0 ..\P03\C6.txt.gz
      python p04_rank6.py --pilot

      While it runs you can open a SECOND Anaconda Prompt (conda activate c7,
      same cd) and try:   python p04_rank6.py --pilot --status
      To repeat the pilot from zero:   python p04_rank6.py --pilot --fresh

  (B) LATER, ONLY AFTER THE ORCHESTRATOR SAYS GO - the full run (about 1 day):
      python p04_rank6.py --go
      Progress:  python p04_rank6.py --status    (in a second window; changes nothing)
      Interrupted? Run  python p04_rank6.py --go  again. Nothing is lost except
      the few patterns that were running at that moment.
      Want to use the PC more comfortably meanwhile?  Stop with Ctrl+C and restart
      with:  python p04_rank6.py --go --workers 6

EXPECTED OUTPUT
  p04_hashes.py --t0 : "[OK] content hash = orchestrator's Linux content hash", then
                       "re-compressed here ...: file hash cb69dd7b... = the Windows file hash"
                       (if your zlib is the one that wrote P03's file), RESULT: PASS
  p04_rank6.py --pilot (last part of the screen):
    FINAL REPORT ... PILOT, then "PILOT -> PROJECTION FOR THE FULL RUN" with the
    projected hours per pass, the projected disk space, and
    "storage policy for the FULL run: S1" (with 150 GB free), then
    "PILOT FINISHED. Do NOT start the full run (--go) until the orchestrator says GO."
    RESULT: PASS
  The pilot writes everything into the sub-folder  P04\pilot\

  Full run (later): about 10 h (pass 1) + about 3-10 h (pass 2) + about 2-3 h
  (pass 3) + about 1-2 h (pass 4), so roughly 17-25 h on this PC with 7 workers;
  disk about 47 GB (certs6\). The pilot prints the exact projection for your PC.

MEMORY / DISK
  At most about 7 GB of RAM for all workers together (option --ram-gb).
  Pilot: well under 1 GB of disk. Full run: about 40-55 GB (storage policy S1).
  The full run stops cleanly if the free disk space falls below 10 GB.

WHAT TO SEND BACK TO THE ORCHESTRATOR (after the pilot)
  P04\pilot\p04_rank6_pilot.log
  P04\pilot\p04_verify6.log
  P04\pilot\summary6.json
  P04\pilot\pilot_projection.json
  P04\p04_hashes.log
  (all are small text files)

IF SOMETHING GOES WRONG
  "No module named flint": you are not in the c7 environment (conda activate c7).
  "another p04_rank6.py seems to be running": a run is already active in this
     folder. If you are sure none is running, delete the file run.lock (or
     pilot\run.lock) and start again.
  Any line "RESULT: FAIL ...": stop and send the log to the orchestrator.
