#!/bin/sh
# Upload exactly a committed tree and atomically install an edge release.
set -eu
cd "$(dirname "$0")/.."

target=${1:?Usage: deploy/update.sh SSH_HOST [GIT_REF]}
revision=$(git rev-parse --verify "${2:-HEAD}^{commit}")
archive=$(mktemp)
trap 'rm -f "$archive"' EXIT HUP INT TERM

git archive --format=tar "$revision" \
	VERSION Caddyfile routes apps hub lib bin systemd deploy services \
	README.md CHANGELOG.md LICENSE >"$archive"

ssh -o BatchMode=yes -- "$target" "set -eu
base=/opt/edge
release=\$base/releases/$revision
install -d -m 0755 \$base/releases
exec 9>\$base/.deploy.lock
flock 9

if [ ! -d \$release ]; then
	staging=\$(mktemp -d \$base/releases/.incoming.XXXXXX)
	trap 'rm -rf \$staging' EXIT
	tar --no-same-owner -xf - -C \$staging
	chmod 0755 \$staging
	mv \$staging \$release
else
	cat >/dev/null
fi

previous=\$(readlink \$base/current || true)
if \"\$release/deploy/install.sh\"; then
	# Keep the active release plus the seven newest. The old uploader only
	# added directories; after a few months /opt/edge/releases becomes an
	# unbounded pile that makes rollback and disk checks harder.
	current=\$(readlink -f \$base/current 2>/dev/null || true)
	for dir in \$(ls -1dt \$base/releases/*/ 2>/dev/null | tail -n +9); do
		[ \"\$(readlink -f \"\$dir\" 2>/dev/null || true)\" = \"\$current\" ] && continue
		rm -rf -- \"\$dir\"
	done
	printf '\nDeployed %s\\n' '$revision'
	exit 0
fi

echo 'edge install failed; rolling back release symlink' >&2
if [ -n \"\$previous\" ] && [ -d \"\$previous\" ] && [ \"\$previous\" != \"\$release\" ]; then
	ln -sfn \"\$previous\" \$base/current
	\"\$previous/deploy/install.sh\" >/dev/null 2>&1 || true
fi
exit 1" <"$archive"
