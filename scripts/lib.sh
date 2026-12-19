# shellcheck shell=bash
# Sourced by the scripts: the checkout, the network commands under the token
# of the nearest .envrc (direnv looks up the tree from the checkout).
set -euo pipefail
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
name=$(basename "$repo")
cd "$repo"

die() { echo "$*" >&2; exit 1; }

# gh and network git with the token; direnv's own log dropped
net() { direnv exec "$repo" "$@" 2> >(grep -v 'direnv: ' >&2); }

# a title, a blank line, lines within 72 columns: the squash commit takes the
# message of the pull request
check_message() {
    awk '/^#/ {next}
         {n++}
         n == 2 && NF {print "line 2: not blank after the title" > "/dev/stderr"; bad = 1}
         length > 72 {print "line " n ": " length " columns" > "/dev/stderr"; bad = 1}
         END {exit bad}' "$1" || die "message $1 refused"
}

# once the pull request of the current branch is merged: main pulled, the
# branch deleted; prints the merge commit, fails while it is open
finish_branch() {
    local branch info pr state merge commits
    branch=$(git branch --show-current)
    [ "$branch" != main ] || die "$name: on main"
    info=$(net gh pr view "$branch" --json number,state,mergeCommit,commits \
        --jq '"\(.number) \(.state) \(.mergeCommit.oid // "-") \([.commits[].oid] | join(","))"' \
        2> /dev/null) || die "$name: $branch has no pull request"
    read -r pr state merge commits <<< "$info"
    [ "$state" = MERGED ] || die "$name: $branch, #$pr $state"
    # a commit of the branch, not one beyond it; GitHub may have merged main in
    [[ ",$commits," == *",$(git rev-parse HEAD),"* ]] || die "$name: $branch beyond #$pr"
    git switch -q main || die "$name: cannot switch to main"
    net git pull -q --ff-only || die "$name: cannot pull main"
    git branch -q -D "$branch" || die "$name: cannot delete $branch"
    echo "$merge"
}
