#!/usr/bin/env bash
set -euo pipefail

data_disk=/mnt/alchemy-data
backup_source="$data_disk/alchemy-release-backups"
backup_target=/var/backups/alchemy

mountpoint -q -- "$data_disk"
mountpoint -q -- "$backup_target"
[ -d "$backup_source" ] && [ ! -L "$backup_source" ] && [ ! -L "$backup_target" ] || exit 1
[ "$(systemctl is-enabled var-backups-alchemy.mount)" = enabled ]

source_device="$(stat -c %d -- "$backup_source")"
data_device="$(stat -c %d -- "$data_disk")"
root_device="$(stat -c %d -- /)"
[ "$source_device" = "$data_device" ]
[ "$source_device" != "$root_device" ]
source_identity="$(stat -c '%d:%i' -- "$backup_source")"
target_identity="$(stat -c '%d:%i' -- "$backup_target")"
[ "$source_identity" = "$target_identity" ]
