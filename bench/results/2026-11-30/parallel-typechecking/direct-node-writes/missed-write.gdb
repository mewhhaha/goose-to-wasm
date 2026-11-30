set pagination off
set follow-fork-mode child
set detach-on-fork on
handle SIGSEGV nostop noprint pass
set environment GOOSE_DELTA_CALLS 0
set environment GOOSE_NATIVE_MEASURE_SPAN 9603:9854
set environment GOOSE_LEASE_LOOKAHEAD 9603:9854:660668
set environment GOOSE_NATIVE_OWNERSHIP 1
set environment GOOSE_NATIVE_PUBLICATION 1
set environment GOOSE_NATIVE_GRANULE 4
set environment GOOSE_NATIVE_NODE_MERGE 1
set environment GOOSE_NATIVE_STATE_FAST 1
set environment GOOSE_NATIVE_TRACE_DIRECT 1
set environment GOOSE_NATIVE_STATE trial
set environment GOOSE_NATIVE_NODE_JOURNAL audit
break sparse_fault
run
disable 1
set $flag = *(unsigned long *)&node_journal_first + 785 * 64 + 8
watch *(long long *)$flag
continue
info symbol $pc
bt 12
x/12i $pc-20
