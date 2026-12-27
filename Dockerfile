FROM python:3.13-slim
WORKDIR /app
# Libraries first, so a change to the code does not download them again
COPY pyproject.toml .
RUN python -c "import tomllib; p = tomllib.load(open('pyproject.toml', 'rb'))['project']; print(*p['dependencies'], *(x for k in ('claude', 'openai', 'ollama') for x in p['optional-dependencies'][k]), sep='\n')" > /tmp/libraries.txt \
 && pip install --no-cache-dir -r /tmp/libraries.txt && useradd app && mkdir /data && chown app /data
COPY . .
RUN pip install --no-cache-dir --no-deps .
USER app
ENV DATABASE=/data/cases.db DATA=/app/demo
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn --factory web.app:create_app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
