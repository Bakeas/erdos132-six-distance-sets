#!/bin/bash
F="/home/claude/final/Erdős 132"; cd "$F/P06"
step(){ echo "=== $(date +%T) START $1"; shift; "$@"; echo "=== $(date +%T) END exit $?"; }
step selftest python3 p06_recertify.py --selftest > "$F/sbx/s0_selftest.out" 2>&1
step t0a python3 p06_gen_check.py --t0a --workers 2 --ram-gb 5 > "$F/sbx/s1_t0a.out" 2>&1
step t0bc python3 p06_recertify.py --level 6 --go --upgrade-limit 4 --workers 2 --cert-workers 2 --ram-gb 6 > "$F/sbx/s2_t0bc.out" 2>&1
step t1 python3 p06_gen_check.py --t1 --workers 2 --ram-gb 5 > "$F/sbx/s3_t1.out" 2>&1
step t1ref python3 p06_gen_check.py --t1-ref --workers 2 > "$F/sbx/s4_t1ref.out" 2>&1
step pilot python3 p06_rank7.py --pilot --workers 2 --ram-gb 5 > "$F/sbx/s5_pilot.out" 2>&1
step fake7 python3 /home/claude/scratch/make_fake7.py "$F/P06" "$F/sbx/fake7" > "$F/sbx/s6_fake7.out" 2>&1
step t3 python3 p06_recertify.py --level 7 --go --rank-dir "$F/sbx/fake7" --allow-pilot-base --out "$F/sbx/t3_recert7_test" --workers 2 --ram-gb 5 > "$F/sbx/s7_t3.out" 2>&1
echo ALLDONE
