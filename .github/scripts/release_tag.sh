set -euo pipefail

remote_ref() {
  local refs
  refs=$(git ls-remote origin "$1") || return
  awk 'NR == 1 {print $1}' <<< "$refs"
}

main_advanced() {
  local remote_main
  remote_main=$(remote_ref refs/heads/main) || return 2
  if [[ -z "$remote_main" ]]; then
    echo "origin/main is missing" >&2
    return 2
  fi
  [[ "$remote_main" != "$ref" ]]
}

skip_if_main_advanced() {
  if main_advanced; then
    echo "Skipping release for $ref because origin/main advanced"
    exit 0
  else
    local status=$?
    if [[ "$status" != 1 ]]; then
      exit "$status"
    fi
  fi
}

ref=$(git rev-parse HEAD)
prerelease=false
if [[ "$GITHUB_REF_NAME" == next ]]; then
  prerelease=true
  version=$(uv run --locked python .github/scripts/release_preview.py)
  message="chore(release): publish v$version from next"
else
  current_version=$(uv version --short)
  # Recover an existing release before evaluating rules against newer tags or refs.
  version=$(git tag --list 'v*' --format='%(refname:strip=2)%09%(*parent)%09%(*subject)' |
    awk -F '\t' -v ref="$ref" -v current="$current_version" '
      $2 == ref && $3 == ("chore(release): bump version " current " → " substr($1, 2)) {
        print substr($1, 2)
      }
    ')
  if [[ -z "$version" ]] && ! version=$(uv run --locked python .github/scripts/release_increment.py "$current_version"); then
    skip_if_main_advanced
    exit 1
  fi
  message="chore(release): bump version $current_version → $version"
fi

if [[ -z "$version" ]]; then
  echo "No release requested for these commits"
  exit 0
fi

tag="v$version"
tagged_ref=$(git rev-parse --verify --quiet "refs/tags/$tag^{commit}" || true)
if [[ -n "$tagged_ref" && $(git rev-parse "$tagged_ref^") == "$ref" && $(git log -1 --format=%s "$tagged_ref") == "$message" ]]; then
  release_ref="$tagged_ref"
else
  if [[ "$prerelease" == false ]]; then
    skip_if_main_advanced
  fi
  if [[ -n "$tagged_ref" ]]; then
    echo "Tag $tag already belongs to a different release commit" >&2
    exit 1
  fi

  git config user.name "github-actions[bot]"
  git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
  if [[ "$prerelease" == true ]]; then
    git switch --detach "$ref"
  fi

  uv version "$version" --no-sync
  uv run --locked python .github/scripts/release_changelog.py "$tag"
  git add pyproject.toml uv.lock CHANGELOG.md
  git commit -m "$message"
  git tag -a "$tag" -m "$message"
  release_ref=$(git rev-parse HEAD)
  if [[ "$prerelease" == true ]]; then
    git push origin "refs/tags/$tag"
  elif ! git push --atomic origin HEAD:refs/heads/main "refs/tags/$tag"; then
    # The server may have accepted the atomic push before the connection failed.
    remote_tag=$(remote_ref "refs/tags/$tag^{}")
    if [[ "$remote_tag" != "$release_ref" ]]; then
      skip_if_main_advanced
      exit 1
    fi
  fi
fi
printf 'ref=%s\ntag=%s\nprerelease=%s\n' "$release_ref" "$tag" "$prerelease" >> "$GITHUB_OUTPUT"
