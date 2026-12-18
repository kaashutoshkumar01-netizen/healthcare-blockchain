# One container: FastAPI backend + the frontend at /app/
# Built and run with `docker compose up` in the authors' environment using a locally made stand-in for the base image
# (registries were blocked there). The Dockerfile itself is unchanged.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY frontend ./frontend
COPY tools ./tools
WORKDIR /app/backend
ENV DATABASE_URL=sqlite:////data/healthcare.db LEDGER_DB=/data/ledger.db RATELIMIT_DB=/data/ratelimit.db
VOLUME ["/data"]
EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import os,urllib.request,sys; p=os.environ.get('PORT','8001'); sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:'+p+'/healthz', timeout=4).status==200 else 1)"
CMD ["sh", "-c", "exec python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-8001} --proxy-headers --forwarded-allow-ips \"*\""]
