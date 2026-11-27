#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 4 ]]; then
    printf 'Usage: %s <job> <release-binary> <input-root> <run-root>\n' "$0" >&2
    exit 2
fi

fail() {
    printf 'Error: %s\n' "$1" >&2
    exit 1
}

job=$1
main_algorithms=km,skm-random,skm-intra,skm-global,skm-global-basic,skm-local,bisecting
section_a=a1,a2,a3,birch2,dim032,dim064,dim128,dim256,dim512,dim1024,g2-1-10,g2-1-20,n1,n2,s1,s2,s3,s4,unbalance,worms_2d

case "$job" in
    A-main) datasets=$section_a; algorithms=$main_algorithms; first=1; last=100 ;;
    A-baselines) datasets=$section_a; algorithms=rkm,rs; first=1; last=1 ;;
    B-main) datasets=birch1,birch3; algorithms=$main_algorithms; first=1; last=100 ;;
    B-baselines) datasets=birch1,birch3; algorithms=rkm,rs; first=1; last=1 ;;
    C-main-1-50) datasets=worms_64d; algorithms=$main_algorithms; first=1; last=50 ;;
    C-main-51-100) datasets=worms_64d; algorithms=$main_algorithms; first=51; last=100 ;;
    C-baselines) datasets=worms_64d; algorithms=rkm,rs; first=1; last=1 ;;
    *) fail "unknown job: $job" ;;
esac

binary=$(realpath -e -- "$2")
input_root=$(realpath -e -- "$3")
run_root=$(realpath -e -- "$4")
[[ -f "$binary" && -x "$binary" ]] || fail "release binary is not executable"
[[ -d "$input_root" && -d "$run_root" ]] || fail "input and run roots must be directories"
command -v flock >/dev/null || fail "flock is required to serialize jobs"

exec 9>"$run_root/.phase9.lock"
flock -n 9 || fail "another job is using this run root"

output="$run_root/$job"
[[ ! -e "$output" && ! -L "$output" ]] || fail "job output already exists: $output"

check_digest() {
    local file=$1 pin=$2 actual expected
    [[ -f "$pin" ]] || fail "missing checksum pin: $pin"
    expected=$(<"$pin")
    actual=$(sha256sum -- "$file")
    actual=${actual%% *}
    [[ "$actual" == "$expected" ]] || fail "checksum mismatch: $file"
}

check_digest "$binary" "$run_root/binary.sha256"
check_digest "$input_root/tests/realdata-sha256.txt" "$run_root/manifest.sha256"

cd "$input_root"
for directory in data gt centroids; do
    count=$(find -L "$directory" -maxdepth 1 -type f -iname '*.txt' -printf '.' | wc -c)
    [[ "$count" -eq 23 ]] || fail "expected 23 text files in $directory, found $count"
done
sha256sum --quiet -c tests/realdata-sha256.txt

mkdir -- "$output"
printf 'Starting %s: %s, runs %s to %s\n' "$job" "$datasets" "$first" "$last"
exec "$binary" --batch --seed 20261126 --log-level 1 --track-progress --snapshots none \
    --init random --repartition both --bisect-select sse --bisect-tries 5 \
    --repeats 1000 --max-swaps 5000 --datasets "$datasets" --algo "$algorithms" \
    --first-run "$first" --runs "$last" -o "$output"
