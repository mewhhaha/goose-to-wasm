#!/usr/bin/env bash
set -euo pipefail

if (($# < 5)); then
    echo "usage: $0 LAUNCHER NODE_PLAN LABEL CUT BATCH [-- runner flags]" >&2
    exit 2
fi

launcher=$1
node_plan=$2
label=$3
shift 3
export GOOSE_FIRST_MEMBER_RETURN=$1 GOOSE_FIRST_MEMBER_BATCH=$2
shift 2
if [[ ${1:-} == -- ]]; then shift; fi

export GOOSE_FIRST_MEMBER_KEYS=${GOOSE_FIRST_MEMBER_KEYS:-1}
export GOOSE_FIRST_MEMBER_BROKER_LIMIT=${GOOSE_FIRST_MEMBER_BROKER_LIMIT:-16}
export GOOSE_FIRST_MEMBER_BROKER=${GOOSE_FIRST_MEMBER_BROKER:-0}
if [[ $GOOSE_FIRST_MEMBER_RETURN == headers ]]; then
    export GOOSE_FIRST_MEMBER_BROKER_ACTIVE=1 GOOSE_FIRST_MEMBER_BROKER_EARLY_ACTIVE=1
else
    unset GOOSE_FIRST_MEMBER_BROKER_ACTIVE GOOSE_FIRST_MEMBER_BROKER_EARLY_ACTIVE
fi
layout=(--member-dense)
if [[ ${GOOSE_FIRST_MEMBER_BATCH_MIRROR:-} == 1 ]]; then layout=(); fi
bash "$launcher" "$label" --only install --pack-split --stream-snapshot file \
    --stream-plan "$node_plan" --pair-image huge "${layout[@]}" "$@"
