FROM astrocrpublic.azurecr.io/runtime:3.1-9

ENV PYTHONPATH=/usr/local/airflow/dags:/usr/local/airflow/include

COPY --chown=astro:0 sql/ /usr/local/airflow/sql/
