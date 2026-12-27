#!/bin/bash
set -euo pipefail
export GOTOOLCHAIN=local GOPROXY=off GOWORK=off GOFLAGS=''
case "$1" in
  build-os)
    python3 minimal/build.py
    python3 minimal/package.py
    ;;
  demo-os)
    python3 minimal/build.py
    app=$(python3 minimal/package.py)
    echo "$app"
    open "$app"
    ;;
  test-os)
    (cd minimal && go test -race -count=1 ./... && go vet ./... &&
      GOOS=linux GOARCH=arm64 CGO_ENABLED=0 go vet ./guest &&
      GOOS=linux GOARCH=arm64 CGO_ENABLED=0 go vet -tags=fault ./guest)
    python3 minimal/build.py --test
    python3 -u minimal/demo_matrix.py
    python3 -u minimal/test_vm.py
    (cd minimal && go run ./cmd/capture)
    python3 -u minimal/negative.py
    swiftc -D SMOKE minimal/host/{Frontend,Viewer,Smoke}.swift -o .local/minimal/smoke
    .local/minimal/smoke
    python3 minimal/package.py
    ;;
  *) exit 2 ;;
esac
