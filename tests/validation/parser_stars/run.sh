#!/usr/bin/env bash
# Three clean, independently compiled archives. Deployment runtime must match its own Cargo target.
set -euo pipefail
test "$BASE" = 75342559d3f594851e0c2d8686118488e0e54fa6
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
git merge-base --is-ancestor "$BASE" "$GITHUB_SHA"
test "$(git rev-parse "$BASE^{tree}")" = 771f80fb71c458a652d70d21423fd73fb5da5de6
test "$(git rev-parse "$BASE:tests/projects")" = 76e4cfe166173968b5b984af597725b7fe38376b
WARN=23151ad0ec4f4c56bfd381a4a19416060fe120cc
git merge-base --is-ancestor "$WARN" "$GITHUB_SHA"
DIR="$GITHUB_WORKSPACE/tests/validation/parser_stars"
E="$RUNNER_TEMP/parser-evidence"
mkdir "$E"
git archive "$WARN" tests/validation/warning_pair | tar -xf - -C "$RUNNER_TEMP"
W="$RUNNER_TEMP/tests/validation/warning_pair"
echo "b973ac1c6c550e8fe2b3760b91eef02a37140a1fe3ecfbb519a42814a318b622  $W/project.py" | sha256sum -c -
echo "09b3ebd0578e30b2793cb26a81aedf1b58a949548aca06543d3b4801d144824b  $W/PyWarningDiamond.cs" | sha256sum -c -
git rev-parse HEAD "$BASE" "$WARN" | tee "$E/inputs"
sha256sum "$DIR"/* "$W/project.py" "$W/PyWarningDiamond.cs" | tee -a "$E/inputs"
B="$RUNNER_TEMP/warning-trial"
mkdir "$B"
git archive "$BASE" | tar -xf - -C "$B"
cd "$RUNNER_TEMP"
dotnet new globaljson --sdk-version 10.0.404 --roll-forward disable
test "$(dotnet --version)" = 10.0.404
rustc --version | grep '^rustc 1.99.1 '
for v in 3.9.25 3.12.13; do
  uv venv --managed-python --python "$v" "$RUNNER_TEMP/warn-$v"
done
cp9="$RUNNER_TEMP/warn-3.9.25/bin/python"
cp12="$RUNNER_TEMP/warn-3.12.13/bin/python"
wheel="$RUNNER_TEMP/pyparsing-3.3.2-py3-none-any.whl"
curl --proto '=https' --fail --retry 3 --silent --show-error -o "$wheel" \
  https://files.pythonhosted.org/packages/10/bd/c038d7cc38edc1aa5bf91ab8068b63d4308c66c4c8bb3cbba7dfbc049f9c/pyparsing-3.3.2-py3-none-any.whl
echo "850ba148bd908d7e2411587e247a1e4f0327839c40e2e5e6d05a007ecc69911d  $wheel" | sha256sum -c -
cd "$B"
"$cp12" -ISB "$W/project.py" | tee "$E/warning-projection"
if "$cp12" -ISB "$W/project.py" > "$E/repeat" 2>&1; then exit 1; fi
dotnet build tests/validation/foreach_pe_audit/PeAudit.csproj -c Release -o "$RUNNER_TEMP/warn-pe"
unset RYUPY_RUNTIME_DIR
pairs=()
for arm in baseline display observer; do
  if test "$arm" != baseline; then
    git apply --check --whitespace=error-all "$DIR/$arm.patch"
    git apply "$DIR/$arm.patch"
  fi
  export CARGO_TARGET_DIR="$RUNNER_TEMP/target-$arm"
  mkdir "$CARGO_TARGET_DIR"
  cargo build --locked -p ryupy-cli
  runtime=("$CARGO_TARGET_DIR"/debug/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll)
  test "${#runtime[@]}" = 1 && test -f "${runtime[0]}"
  pairs+=("$CARGO_TARGET_DIR/debug/ryupy" "${runtime[0]}")
done
sha256sum "${pairs[@]}" | tee -a "$E/inputs"
cd "$E"
"$cp12" -uISB "$DIR/check.py" "$wheel" "$RUNNER_TEMP/warn-pe/PeAudit.dll" "$cp9" "$cp12" "${pairs[@]}" | tee paired.log
