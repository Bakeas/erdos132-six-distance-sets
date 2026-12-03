Sandbox reference outputs of P07 (Linux sandbox, 2 cores, Python 3.13.18, python-flint 0.9.0, sympy 1.14.0).
  t1/              the T1 run: the three leaf certificates (leaf_*.json), t1_summary.json, both logs.
                   Check them on Windows too:  python p07_leaves_check.py --dir reference_logs\t1
  check2_selftest/ p07_check2.py --selftest
  check2_pilot/    p07_check2.py --pilot on the SMALL sandbox tree (8 tiny level-6 files; not a projection
                   for your PC; your pilot gives the real projection)
  agree/           p07_agree.py on 5,000 sandbox certificates + tampered versions (both checkers)
  cm_selftest/     p07_cm.py --selftest
  cm_pilot/        p07_cm.py --pilot on the sandbox inputs (the level-6 sample and the 76 recertified kills are
                   the real lists; the level-7 sample is a SANDBOX STAND-IN, see P07_report.md)
  cm_rec/          the CM path on all 76 recertified level-6 kills (sandbox, cap 120 s)
  manifest/        p07_manifest.py on the sandbox tree (small; for the format only)
  similarity.txt   p07_similarity.py
  p07_make_*.py    sandbox-only test-data makers (they call the UNCHANGED engines to produce genuine
                   certificates for the agreement test; not needed on your PC)
