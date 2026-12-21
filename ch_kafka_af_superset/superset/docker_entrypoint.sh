#!/bin/bash

echo "Start install clickhouse-connect"
pip install clickhouse-connect
echo "Start install psycopg2-binary"
pip install psycopg2-binary
echo "Start install Pillow"
pip install Pillow
echo "Apply previous calendar quarter patch"
python /etc/superset/patches/previous_calendar_quarter.py || exit 1
echo "Init superset"
/docker-entrypoint-initdb.d/superset_init.sh
echo "Start superset"
superset run -h 0.0.0.0 -p 8088