Sandbox reference logs for P04 (Linux, 2 threads, Python 3.13.18, python-flint 0.9.0, zlib-ng 1.3.1).
All runs used the final P04 code (the same files as in this package) and Bakeas's Windows P03 files.

p04_hashes_t0_sandbox.log            T0: content hash vs file hash of C6.txt.gz
p04_rank6_pilot_sandbox.log          the reference pilot, three sessions of the same command:
                                       1) killed hard (SIGKILL of the whole process group) during pass 1
                                          -> this session ends abruptly, without a RESULT line (expected)
                                       2) resumed; Ctrl+C during pass 3 -> "RESULT: FAIL interrupted"
                                       3) resumed -> RESULT: PASS
p04_verify6_pilot_sandbox.log        pass 3 of the pilot (interrupted once, then PASS), plus one
                                     standalone run (python p04_verify6.py --dir pilot): PASS
status_during_pilot_sandbox.txt      "python p04_rank6.py --pilot --status" while the pilot ran
summary6_pilot_sandbox.json          the pilot's summary
pilot_projection_sandbox.json        the pilot's projection (for the SANDBOX, 2 workers, 32 GB disk:
                                     its hours and "policy: None" do NOT apply to Bakeas's PC)
p04_rank6_fullpath_debug_sandbox.log the full-run code path (--go) at small scale: 1 pattern from each of
p04_verify6_fullpath_debug_sandbox.log  the 1,075 chunks, storage policy S1 forced (hidden test options)
t_journal_sandbox.txt                output of sandbox_tests/t_journal.py (journal damage/recovery test)
