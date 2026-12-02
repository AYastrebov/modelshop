#!/bin/sh
# First-time setup: creates .env with a random token and the projects folder.
# Safe to run again: an existing .env is left alone.
set -eu
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  uid="$(id -u)"; gid="$(id -g)"
  # containers should not run as root: fall back to 1000 and hand the data folder to it
  [ "$uid" = 0 ] && uid=1000 && gid=1000
  token="$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')"
  umask 077
  sed -e "s|^MODELSHOP_TOKEN=.*|MODELSHOP_TOKEN=$token|" \
      -e "s|^MODELSHOP_UID=.*|MODELSHOP_UID=$uid|" \
      -e "s|^MODELSHOP_GID=.*|MODELSHOP_GID=$gid|" .env.example > .env
  echo "created .env"
fi

data="$(grep '^MODELSHOP_DATA=' .env | cut -d= -f2-)"
uid="$(grep '^MODELSHOP_UID=' .env | cut -d= -f2-)"
gid="$(grep '^MODELSHOP_GID=' .env | cut -d= -f2-)"
mkdir -p "$data"
if [ "$(id -u)" = 0 ]; then
  chown "$uid:$gid" "$data"
elif [ ! -w "$data" ]; then
  echo "warning: $data is not writable by $(id -un); fix its owner before starting"
fi

echo "token: $(grep '^MODELSHOP_TOKEN=' .env | cut -d= -f2-)"
echo "next:  docker compose up -d --build"
