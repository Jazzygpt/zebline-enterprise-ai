FROM python:3.13-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir ".[claude,openai,ollama]" && useradd app && mkdir /data && chown app /data
USER app
ENV DATABASE=/data/cases.db DATA=/app/demo
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn --factory web.app:create_app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
