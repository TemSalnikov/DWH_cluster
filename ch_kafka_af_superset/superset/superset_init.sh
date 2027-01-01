#!/bin/bash

set -e

# Create an admin user on first start. Existing admin must not fail restarts.
if ! superset fab create-admin \
  --username admin \
  --firstname admin \
  --lastname admin \
  --email admin@example.com \
  --password admin; then
  echo "Admin user already exists or could not be created; continuing"
fi

# Initialize the database
superset db upgrade

# Create default roles and permissions
superset init
