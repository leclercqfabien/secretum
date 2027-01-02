#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
#
# Build Secretum.app and its disk image, on a Mac with the Apple command line tools and uv.
#
#   build.sh OUTPUT_FOLDER
#
# SIGNING_IDENTITY: "Developer ID Application: …", to sign for distribution. Without it, the
# application has an ad hoc signature and macOS blocks it once downloaded.
# NOTARY_PROFILE: the keychain profile recorded by `xcrun notarytool store-credentials`. It is
# needed with SIGNING_IDENTITY: an application signed but not notarised is blocked too.
# The private key and the password stay in the keychain: this script never reads them.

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
readonly IDENTITY="${SIGNING_IDENTITY:-}" PROFILE="${NOTARY_PROFILE:-}"
if [ -n "${IDENTITY}" ] && [ -z "${PROFILE}" ]; then
    echo "build.sh: set NOTARY_PROFILE too, to have the application notarised" >&2
    exit 2
fi
command -v uv >/dev/null || { echo "build.sh: install uv first" >&2; exit 1; }
# What is built is what is committed (R-36).
git -C "${REPO}" diff --quiet HEAD -- || { echo "build.sh: commit the changes first" >&2; exit 1; }
readonly APP="${OUTPUT}/Secretum.app"
readonly RESOURCES="${APP}/Contents/Resources"

work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

# notarise FILE: have FILE checked by Apple, and stop unless it is accepted. The answer is
# read, since notarytool may end without an error on a refusal.
notarise() {
    local answer="${work}/notary.plist" id status
    xcrun notarytool submit "$1" --keychain-profile "${PROFILE}" --wait \
        --output-format plist >"${answer}"
    status="$(/usr/libexec/PlistBuddy -c "Print :status" "${answer}")"
    id="$(/usr/libexec/PlistBuddy -c "Print :id" "${answer}")"
    echo "notarisation of $(basename "$1"): ${status} (${id})"
    # Read also after a success: it may hold warnings.
    xcrun notarytool log "${id}" --keychain-profile "${PROFILE}"
    [ "${status}" = "Accepted" ]
}

rm -rf "${APP}"
mkdir -p "${APP}/Contents/MacOS" "${RESOURCES}/bin" "${RESOURCES}/secretum"

swiftc -O -swift-version 5 -parse-as-library -target arm64-apple-macos26.0 \
    -o "${APP}/Contents/MacOS/Secretum" "${HERE}"/*.swift

# Only the files that the installation needs.
git -C "${REPO}" archive HEAD pyproject.toml uv.lock README.md LICENSE src scripts/install.sh |
    tar -x -C "${RESOURCES}/secretum"
install -m 0755 "${HERE}/engine.sh" "${RESOURCES}/engine.sh"
cp -R "${HERE}/licences" "${RESOURCES}/licences"

iconset="${work}/Secretum.iconset"
mkdir "${iconset}"
for size in 16 32 128 256 512; do
    sips -z "${size}" "${size}" "${HERE}/images/icon.png" \
        --out "${iconset}/icon_${size}x${size}.png" >/dev/null
    sips -z "$((size * 2))" "$((size * 2))" "${HERE}/images/icon.png" \
        --out "${iconset}/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns -o "${RESOURCES}/Secretum.icns" "${iconset}"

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

# The hardened runtime, which the notarisation asks for, is set in every case: what is tried
# without a certificate then behaves as what is distributed.
options=(--force --options runtime --sign "${IDENTITY:--}")
[ -z "${IDENTITY}" ] || options+=(--timestamp)
codesign "${options[@]}" "${RESOURCES}/bin/uv"
codesign "${options[@]}" "${APP}"
codesign --verify --strict --deep "${APP}"

if [ -n "${IDENTITY}" ]; then
    # Each one carries its ticket: the application, copied out of the image, opens without
    # a request to Apple.
    ditto -c -k --keepParent "${APP}" "${work}/Secretum.zip"
    notarise "${work}/Secretum.zip"
    xcrun stapler staple "${APP}"
fi

readonly IMAGE="${OUTPUT}/Secretum-${version}.dmg"
rm -f "${IMAGE}"
# dmgbuild and its dependencies, at the versions and with the hashes of uv.lock, in an
# environment of their own.
UV_PROJECT_ENVIRONMENT="${work}/dmg" uv run --project "${REPO}" --frozen --only-group dmg \
    dmgbuild -s "${HERE}/dmg.py" -D "app=${APP}" -D "images=${HERE}/images" \
    -D "icon=${RESOURCES}/Secretum.icns" Secretum "${IMAGE}"

if [ -n "${IDENTITY}" ]; then
    codesign --force --timestamp --sign "${IDENTITY}" "${IMAGE}"
    notarise "${IMAGE}"
    xcrun stapler staple "${IMAGE}"
    # What macOS will say of the two on another Mac.
    spctl --assess --type open --context context:primary-signature --verbose "${IMAGE}"
    spctl --assess --type execute --verbose "${APP}"
fi
hdiutil verify -quiet "${IMAGE}"
# Last: the signature and the ticket change the file.
(cd "${OUTPUT}" && shasum -a 256 "Secretum-${version}.dmg")
