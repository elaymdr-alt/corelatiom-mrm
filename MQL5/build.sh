#!/usr/bin/env bash
# Build the MQL5 sources into the terminal data folder and compile them.
#
#   ./build.sh              build every .mq5 under Experts/CorrEngine
#   ./build.sh CorrEngine   build one target
#
# The project folder is the source of truth; the terminal only ever holds a
# copy. Set MT5_DATA to override the detected terminal data directory.
set -uo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
METAEDITOR="/c/Program Files/MetaTrader 5/metaeditor64.exe"

if [[ -z "${MT5_DATA:-}" ]]; then
  for root in "$APPDATA"/MetaQuotes/Terminal/*/; do
    if [[ -d "${root}MQL5" && -d "${root}config" ]]; then
      MT5_DATA="${root}MQL5"
      break
    fi
  done
fi
if [[ -z "${MT5_DATA:-}" ]]; then
  echo "cannot locate the MT5 data folder; set MT5_DATA" >&2
  exit 1
fi

DATA_ROOT="$(dirname "$MT5_DATA")"
mkdir -p "$MT5_DATA/Include/CorrEngine" "$MT5_DATA/Experts/CorrEngine"

cp -f "$SRC"/Include/CorrEngine/*.mqh "$MT5_DATA/Include/CorrEngine/" 2>/dev/null
cp -f "$SRC"/Experts/CorrEngine/*.mq5 "$MT5_DATA/Experts/CorrEngine/" 2>/dev/null

targets=("$@")
if [[ ${#targets[@]} -eq 0 ]]; then
  while IFS= read -r file; do targets+=("$(basename "$file" .mq5)"); done < <(ls "$SRC"/Experts/CorrEngine/*.mq5)
fi

failures=0
for name in "${targets[@]}"; do
  source_file="$MT5_DATA/Experts/CorrEngine/${name}.mq5"
  binary_file="$MT5_DATA/Experts/CorrEngine/${name}.ex5"
  if [[ ! -f "$source_file" ]]; then
    echo "missing target: $name" >&2
    failures=$((failures + 1))
    continue
  fi

  log_file="$DATA_ROOT/${name}.compile.log"
  # rm is blocked by the sandbox's safe-delete guard, so staleness is detected by
  # comparing mtimes instead: a crashed compiler leaves both files untouched.
  log_before=$(stat -c %Y "$log_file" 2>/dev/null || echo 0)
  ex5_before=$(stat -c %Y "$binary_file" 2>/dev/null || echo 0)

  for attempt in 1 2 3; do
    "$METAEDITOR" /compile:"$(cygpath -w "$source_file")" /log:"$(cygpath -w "$log_file")" >/dev/null 2>&1
    log_after=$(stat -c %Y "$log_file" 2>/dev/null || echo 0)
    ex5_after=$(stat -c %Y "$binary_file" 2>/dev/null || echo 0)
    if [[ "$log_after" != "$log_before" || "$ex5_after" != "$ex5_before" ]]; then
      break
    fi
    echo "    retry $name (compiler produced nothing, attempt $attempt)"
  done

  log_after=$(stat -c %Y "$log_file" 2>/dev/null || echo 0)
  ex5_after=$(stat -c %Y "$binary_file" 2>/dev/null || echo 0)
  if [[ "$log_after" == "$log_before" && "$ex5_after" == "$ex5_before" ]]; then
    echo "FAIL $name — compiler crashed on every attempt, no output"
    failures=$((failures + 1))
    continue
  fi

  text=$(iconv -f UTF-16LE -t UTF-8 "$log_file" 2>/dev/null)
  errors=$(printf '%s\n' "$text" | grep -c ": error ")
  warnings=$(printf '%s\n' "$text" | grep -c ": warning ")
  if [[ "$errors" -gt 0 ]]; then
    echo "FAIL $name — $errors error(s), $warnings warning(s)"
    printf '%s\n' "$text" | grep -E ": error |: warning " | sed 's/^/    /'
    failures=$((failures + 1))
  else
    echo "OK   $name — 0 errors, $warnings warning(s) · ex5 $(date -r "$binary_file" +%H:%M:%S)"
    [[ "$warnings" -gt 0 ]] && printf '%s\n' "$text" | grep ": warning " | sed 's/^/    /'
  fi
done

echo
if [[ "$failures" -gt 0 ]]; then
  echo "$failures target(s) failed"
  exit 1
fi
echo "all targets compiled"
