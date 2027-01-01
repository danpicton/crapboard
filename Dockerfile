FROM python:3.15-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CRAPBOARD_DATA_DIR=/data

WORKDIR /app
COPY crapboard/*.py ./crapboard/
RUN install -d -o 10001 -g 10001 /data

USER 10001:10001
EXPOSE 8000
ENTRYPOINT ["python", "-m", "crapboard.web"]
CMD ["--host", "0.0.0.0"]
