#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
#
# Build Secretum.app and its ZIP archive, on a Mac with the Apple command line tools.
#
#   build.sh OUTPUT_FOLDER
#
# SIGNING_IDENTITY: "Developer ID Application: ..." to sign for distribution. Without
# it, the application has an ad hoc signature and macOS blocks it once downloaded.

set -euo pipefail

readonly UV_VERSION=0.11.32
readonly UV_SHA256=ed336d0ba49db8ef89b2b41fffa372ce63bd032f22a56f001c265891aec32829
readonly UV_NAME=uv-aarch64-apple-darwin

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
[ "$#" -eq 1 ] || { echo "usage: build.sh OUTPUT_FOLDER" >&2; exit 2; }
mkdir -p "$1"
OUTPUT="$(cd "$1" && pwd)"
readonly HERE REPO OUTPUT
# What is built is what is committed (R-36).
git -C "${REPO}" diff --quiet HEAD -- || { echo "build.sh: commit the changes first" >&2; exit 1; }
readonly APP="${OUTPUT}/Secretum.app"
readonly RESOURCES="${APP}/Contents/Resources"

work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

rm -rf "${APP}"
mkdir -p "${APP}/Contents/MacOS" "${RESOURCES}/bin" "${RESOURCES}/secretum"

swiftc -O -swift-version 5 -parse-as-library -target arm64-apple-macos26.0 \
    -o "${APP}/Contents/MacOS/Secretum" "${HERE}"/*.swift

# Only the files that the installation needs.
git -C "${REPO}" archive HEAD pyproject.toml uv.lock README.md LICENSE src scripts/install.sh |
    tar -x -C "${RESOURCES}/secretum"
install -m 0755 "${HERE}/engine.sh" "${RESOURCES}/engine.sh"
cp -R "${HERE}/licences" "${RESOURCES}/licences"

curl -fsSL -o "${work}/uv.tar.gz" \
    "https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/${UV_NAME}.tar.gz"
echo "${UV_SHA256}  ${work}/uv.tar.gz" | shasum -a 256 -c - >/dev/null
tar -xzf "${work}/uv.tar.gz" -C "${work}"
install -m 0755 "${work}/${UV_NAME}/uv" "${RESOURCES}/bin/uv"

version="$(sed -n 's/^version = "\(.*\)"$/\1/p' "${REPO}/pyproject.toml" | head -1)"
build="$(git -C "${REPO}" rev-list --count HEAD)"
commit="$(git -C "${REPO}" rev-parse --short=7 HEAD)" # tells two builds of a version apart
# Apple accepts digits and dots only: 0.1.0b1 is shown as 0.1.0.
sed -e "s/@VERSION@/${version%%[!0-9.]*}/" -e "s/@BUILD@/${build}/" \
    -e "s/@FULLVERSION@/${version}/" -e "s/@COMMIT@/${commit}/" \
    "${HERE}/Info.plist" >"${APP}/Contents/Info.plist"

options=(--force --sign "${SIGNING_IDENTITY:--}")
[ -z "${SIGNING_IDENTITY:-}" ] || options+=(--options runtime --timestamp)
codesign "${options[@]}" "${RESOURCES}/bin/uv"
codesign "${options[@]}" "${APP}"
codesign --verify --strict --deep "${APP}"

ditto -c -k --keepParent "${APP}" "${OUTPUT}/Secretum-${version}.zip"
(cd "${OUTPUT}" && shasum -a 256 "Secretum-${version}.zip")
