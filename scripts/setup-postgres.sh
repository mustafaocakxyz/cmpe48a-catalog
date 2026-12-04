#!/bin/sh
# Run on catalog-db after PostgreSQL is installed.
# The database password is passed in, not stored in this file.
#
#   sudo POSTGRES_PASSWORD='pick-a-long-password' sh setup-postgres.sh
#
# The VM has no public address. Packages were installed once, during setup,
# by attaching an external IP and removing it afterward. Port 5432 is allowed
# only from the cluster pod range 10.80.0.0/14, by the firewall rule
# catalog-db-from-pods, and only on instances tagged catalog-db.
set -eu
if [ -z "${POSTGRES_PASSWORD:-}" ]; then
  echo "POSTGRES_PASSWORD is required" >&2
  exit 1
fi
sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='catalog'" | grep -q 1 \
  || sudo -u postgres psql -c "CREATE USER catalog WITH PASSWORD '${POSTGRES_PASSWORD}';"
sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='catalog'" | grep -q 1 \
  || sudo -u postgres psql -c "CREATE DATABASE catalog OWNER catalog;"
PGCONF=$(sudo -u postgres psql -tAc "SHOW config_file")
PGHBA=$(sudo -u postgres psql -tAc "SHOW hba_file")
sudo sed -i "s/^#\\?listen_addresses.*/listen_addresses = '*'/" "$PGCONF"
sudo grep -q "10.80.0.0/14" "$PGHBA" || echo "host catalog catalog 10.80.0.0/14 scram-sha-256" | sudo tee -a "$PGHBA" >/dev/null
sudo grep -q "10.128.0.0/20" "$PGHBA" || echo "host catalog catalog 10.128.0.0/20 scram-sha-256" | sudo tee -a "$PGHBA" >/dev/null
sudo systemctl restart postgresql
echo "PostgreSQL is listening for the catalog user on the private network."
