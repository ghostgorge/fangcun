#!/bin/bash
# packaging/attach.sh FILE SUFFIX : put a build into the release of this tag
# as fangcun-<version>-<SUFFIX>.  Only for the workflow.
set -e
name="fangcun-${GITHUB_REF_NAME#v}-$2"
cp "$1" "$name"
for try in 1 2 3; do
    gh release upload "$GITHUB_REF_NAME" "$name" --clobber && exit 0
    sleep 10
done
exit 1
