FROM apache/superset:6.1.0

USER root

# Lean 6.1.0 image has no DB drivers. Install them into the image venv.
RUN . /app/.venv/bin/activate && \
    uv pip install --no-cache \
      psycopg2-binary \
      "clickhouse-connect>=0.13.0" \
      Pillow

COPY compile_translations.py /tmp/compile_translations.py
RUN /app/.venv/bin/python /tmp/compile_translations.py && \
    chown -R superset:superset /app/superset/translations && \
    rm -f /tmp/compile_translations.py

USER superset
