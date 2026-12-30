#!/usr/bin/env bash
# Creates .env with random passwords. Run once: ./setup.sh
set -euo pipefail
cd "$(dirname "$0")"

password() { LC_ALL=C tr -dc 'abcdefghjkmnpqrstuvwxyz23456789' < <(head -c 4096 /dev/urandom) | cut -c "1-$1"; }

if [ -e .env ]; then
  echo ".env already exists, so nothing was changed."
else
  umask 077
  while IFS= read -r line; do
    case "$line" in
      POSTGRES_PASSWORD=change-me) echo "POSTGRES_PASSWORD=$(password 28)" ;;
      DEMO_*_PASSWORD=change-me) echo "${line%%=*}=$(password 12)" ;;
      *) echo "$line" ;;
    esac
  done < .env.example > .env
  echo "Created .env with random passwords."
fi

echo; echo "Demo accounts:"
sed -nE 's/^DEMO_SUPER_ADMIN_PASSWORD=/  superadmin@example.com   /p; s/^DEMO_ORG_ADMIN_PASSWORD=/  orgadmin@example.com     /p; s/^DEMO_DEPT_STAFF_PASSWORD=/  deptstaff@example.com    /p; s/^DEMO_VIEWER_PASSWORD=/  viewer@example.com       /p' .env
echo; echo "Next: docker compose up --build -d     then open http://localhost:8080"
